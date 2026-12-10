# =============================================================================
# HYDRA-UMC-VISUAL-SERVOING-API - src/hydra_umc_visual_servoing_api/api.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Plain JSON/HTTP surface (stdlib http.server) - same convention as
HYDRA-UMC-DATALAKE's/HYDRA-UMC-PRODUCTION-REPORTS' own api.py in this
family. Real gap this closes: main.py's `correct`/`request` subcommands
already run this project's real PBVS correction law and its real
authorization gate (servo.py/authorization.py) - but only as a one-shot
CLI, unreachable from HYDRA-UMC-SERVER or any other real caller. Both
routes below call the exact same functions the CLI does, with the exact
same "x,y,z,roll,pitch,yaw" pose string format (Pose6D.parse) rather than
inventing a second, parallel pose encoding to keep in sync.

Outcome is a POST-body concept here, not an HTTP status concept:
INHIBITED/REJECTED are real, correctly-computed decisions, not server
errors, so /request answers 200 for all three outcomes - 400 is reserved
for a genuinely malformed request body.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .health_route import HealthRouteMixin
from .service_metrics import MetricsHandlerMixin
from .access import authorized, reject
from .safety_source import SafetyZonesClient
from .state_verification import StateVerifier
from .authorization import AuthorizationPolicy, RequestOutcome, VisualTargetRequest, authorize_correction
from .contract import IDENTIFIER, SCHEMA_VERSION, ContractError, check_request_body, validate_velocity_command
from datetime import datetime, timezone

from .authorization import SDK_SAFETY_STATES, READY_SAFETY_STATE  # noqa: F401
from .ibvs import IbvsPolicy, compute_ibvs_command
from .limits import ServoLimits
from .pose import Pose6D, PoseParseError
from .servo_log import ServoLog, ServoLogPolicy, make_record
from .servo import VelocityCommand, compute_pose_error, compute_velocity_command, is_converged
from .session import (
    DEFAULT_FILTER_ALPHA,
    DEFAULT_HYSTERESIS,
    DEFAULT_MAX_ANGULAR_ACCELERATION,
    DEFAULT_MAX_GAIN_PERIOD,
    DEFAULT_MAX_LINEAR_ACCELERATION,
    DEFAULT_PERIOD_S,
    DEFAULT_VISION_TIMEOUT_S,
    ServoSession,
    SessionConfig,
)
from hydra_umc_visual_servoing_api.finite import is_finite
from hydra_umc_visual_servoing_api.host_guard import HostGuardMixin

# Servoing sessions the service keeps at the same time, and how long one may sit unused before it is dropped.
MAX_SESSIONS = 8
# A bare safety_state string ("READY") carries no time: it is whatever the caller says, for as long as the caller says it.
# By default the service wants the SafetyState object with its timestamp and refuses to move on a bare string;
# the switch below (serve --accept-legacy-safety-string) restores the old behaviour.
DEFAULT_ACCEPT_LEGACY_SAFETY_STRING = False
# A timestamp this far in the future (clock skew) is tolerated; further than that it is not a believable reading.
SAFETY_CLOCK_SKEW_MS = 2000.0
SESSION_IDLE_SECONDS = 300.0

ZERO_COMMAND = VelocityCommand(vx=0.0, vy=0.0, vz=0.0, wroll=0.0, wpitch=0.0, wyaw=0.0)
REQUIRED = object()  # marks a field without a default: the request must carry it


def _number(body: dict, key: str, default: object) -> float:
    """`body[key]` as a float; a boolean or a non-number is an error, never converted."""
    if key not in body:
        if default is REQUIRED:
            raise KeyError(key)
        return default  # type: ignore[return-value]
    value = body[key]
    if value is None and default is not REQUIRED:
        return default  # type: ignore[return-value]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be a number, got {value!r}")
    if not is_finite(value):
        raise ValueError(f"{key} must be finite, got {value!r}")
    return float(value)


def _ceiling(body: dict, key: str, ceiling: float) -> float:
    """`body[key]`, which may be smaller than `ceiling` and never larger."""
    value = _number(body, key, ceiling)
    if value > ceiling:
        raise ValueError(f"{key} {value} is looser than this service's maximum {ceiling}")
    return value


def _write_json(handler: BaseHTTPRequestHandler, status: int, payload: object) -> None:
    body = json.dumps(payload, default=lambda o: asdict(o) if hasattr(o, "__dataclass_fields__") else str(o)).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _write_error(handler: BaseHTTPRequestHandler, status: int, message: str) -> None:
    _write_json(handler, status, {"error": message})


MAX_BODY_BYTES = 1024 * 1024
# How much of an oversized body this drains before responding - a real,
# reproducible race already found and fixed for this exact class of gap
# in HYDRA-UMC-ANOMALY-DETECTOR: rejecting an over-limit request without
# reading any of it left the client's own send() still in flight when the
# handler closed the connection, so on a body bigger than the OS socket
# buffer the client
# saw a raw ConnectionAbortedError instead of this clean 400. Draining up
# to this many bytes lets the client finish sending before the response
# goes out, without ever holding more than one bounded read in memory.
DRAIN_CAP_BYTES = MAX_BODY_BYTES * 16


def _read_json_body(handler: BaseHTTPRequestHandler) -> dict:
    try:
        length = int(handler.headers.get("Content-Length", 0))
    except ValueError as error:
        raise ValueError("Content-Length must be an integer") from error
    if length < 0 or length > MAX_BODY_BYTES:
        if 0 <= length <= DRAIN_CAP_BYTES:
            handler.rfile.read(length)
        raise ValueError(f"request body must contain 0-{MAX_BODY_BYTES} bytes")
    raw = handler.rfile.read(length) if length else b"{}"
    return json.loads(raw)


# GET path the project manifest declares as the health probe; it carries no token
HEALTH_PATH = "/stats"


def resolve_safety_state(raw: object, *, max_age_ms: float, accept_legacy_string: bool, now: datetime | None = None) -> tuple[str, str | None]:
    """The safety state a correction may be judged with, and why it is not READY when it is not.

    A request that does not carry the SDK SafetyState object (state + timestamp_utc) with a recent timestamp is
    INHIBITED, never READY: no answer, an old answer or a malformed one all mean "the cell has not confirmed it is
    safe". A bare string is only believed when the service was started with the legacy switch.
    """
    if isinstance(raw, str):
        if accept_legacy_string:
            return raw, None
        return "INHIBITED", (
            "safety_state is a bare string without a time: send the SafetyState object (state and timestamp_utc) "
            "or start the service with --accept-legacy-safety-string"
        )
    if not isinstance(raw, dict):
        return "INHIBITED", "safety_state must be the SafetyState object or a string"
    state = raw.get("state")
    if not isinstance(state, str) or state not in SDK_SAFETY_STATES:
        return "INHIBITED", f"safety_state.state must be one of {sorted(SDK_SAFETY_STATES)}"
    stamp = raw.get("timestamp_utc")
    if not isinstance(stamp, str):
        return "INHIBITED", "safety_state carries no timestamp_utc: the cell has not confirmed it is safe now"
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return "INHIBITED", "safety_state.timestamp_utc is not an ISO-8601 time"
    if moment.tzinfo is None:
        return "INHIBITED", "safety_state.timestamp_utc has no time zone"
    age_ms = ((now or datetime.now(timezone.utc)) - moment).total_seconds() * 1000.0
    if age_ms > max_age_ms:
        return "INHIBITED", f"safety_state is {age_ms:.0f} ms old, more than the {max_age_ms:.0f} ms allowed"
    if age_ms < -SAFETY_CLOCK_SKEW_MS:
        return "INHIBITED", "safety_state.timestamp_utc is in the future"
    return state, None


class Handler(HostGuardMixin, HealthRouteMixin, MetricsHandlerMixin, BaseHTTPRequestHandler):
    server: "VisualServoingServer"
    metrics_service = "hydra-umc-visual-servoing-api"

    # Seconds a client may stay silent on its connection before the server
    # drops it, so a client that connects and sends nothing cannot hold a
    # handler thread forever. Socket I/O only; never the time a correction takes.
    timeout = 15.0

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass  # quiet by default, same reasoning as this family's other api.py files

    def do_GET(self) -> None:  # noqa: N802
        if self.serve_health(self.server.token):
            return
        if self.serve_metrics(authorized=authorized(self, self.server.token, self.server.identity_key)):
            return
        # the health path of the manifest stays open so the service registry can probe the service without the token, unless the identity of HYDRA-UMC-SERVER is on: then nothing is open
        if (urlparse(self.path).path != HEALTH_PATH or self.server.identity_key is not None) and not authorized(self, self.server.token, self.server.identity_key):
            reject(self)
            return
        path = urlparse(self.path).path
        if path == "/stats":
            _write_json(self, 200, {"role": self.server.role})
        else:
            _write_error(self, 404, "not found")

    def do_DELETE(self) -> None:  # noqa: N802
        if not authorized(self, self.server.token, self.server.identity_key):
            reject(self)
            return
        parts = urlparse(self.path).path.strip("/").split("/")
        if len(parts) == 2 and parts[0] == "sessions":
            if self.server.drop_session(parts[1]):
                _write_json(self, 200, {"closed": parts[1]})
            else:
                _write_error(self, 404, "no such session")
        else:
            _write_error(self, 404, "not found")

    def do_POST(self) -> None:  # noqa: N802
        if not authorized(self, self.server.token, self.server.identity_key):
            reject(self)
            return
        path = urlparse(self.path).path
        try:
            body = _read_json_body(self)
        except (json.JSONDecodeError, ValueError) as e:
            _write_error(self, 400, f"malformed JSON body: {e}")
            return
        # `_read_json_body`'s own return type annotation says
        # `dict`, but json.loads() happily returns whatever the body's
        # top-level JSON value actually was - a list ([]), null, a bare
        # string or number are all syntactically valid JSON that parses
        # without error. Every route below immediately does
        # body["current"]/body.get(...), which raises an uncaught
        # TypeError (not KeyError - _parse_poses' own except clause never
        # catches it) for any of those - crashing the handler thread with
        # no HTTP response at all instead of a clean 400. Checked once,
        # centrally, for both routes rather than duplicating this guard.
        if not isinstance(body, dict):
            _write_error(self, 400, f"request body must be a JSON object, got {type(body).__name__}")
            return
        if path == "/correct":
            self._handle_correct(body)
        elif path == "/request":
            self._handle_request(body)
        elif path == "/ibvs/correct" and self.server.ibvs.enabled:
            self._handle_ibvs(body)
        elif path == "/sessions":
            self._handle_session_open(body)
        elif path.startswith("/sessions/") and path.count("/") == 3:
            _, _, session_id, action = path.split("/")
            self._handle_session_step(session_id, action, body)
        else:
            _write_error(self, 404, "not found")

    def _parse_poses(self, body: dict) -> tuple[Pose6D, Pose6D] | None:
        """Shared real parse for both routes - writes the real 400 itself
        and returns None on failure, same pattern as this family's other
        api.py files' _build_*_report helpers."""
        try:
            current = Pose6D.coerce(body["current"])
            target = Pose6D.coerce(body["target"])
        except KeyError as e:
            _write_error(self, 400, f"missing required field: {e}")
            return None
        except PoseParseError as e:
            _write_error(self, 400, str(e))
            return None
        return current, target

    def _effective_limits(self, body: dict) -> dict[str, float | None]:
        """The limits for this request: the server's own, optionally tightened
        by the caller. Asking for something looser than the server allows is an
        error (400), never silently honoured and never silently ignored."""
        limits = self.server.limits

        def at_least(key: str, floor: float) -> float:
            value = _number(body, key, floor)
            if value < floor:
                raise ValueError(f"{key} {value} is looser than this service's minimum {floor}")
            return value

        def at_most(key: str, ceiling: float, default: float | None = None) -> float:
            value = _number(body, key, ceiling if default is None else default)
            if value > ceiling:
                raise ValueError(f"{key} {value} is looser than this service's maximum {ceiling}")
            return value

        calibration = _number(body, "max_calibration_age_days", None)
        if limits.max_calibration_age_days is not None:
            if calibration is None:
                calibration = limits.max_calibration_age_days
            elif calibration > limits.max_calibration_age_days:
                raise ValueError(
                    f"max_calibration_age_days {calibration} is looser than this service's maximum "
                    f"{limits.max_calibration_age_days}"
                )
        return {
            "min_confidence": at_least("min_confidence", limits.min_confidence),
            "max_data_age_ms": at_most("max_data_age_ms", limits.max_data_age_ms),
            "max_calibration_age_days": calibration,
            "gain": at_most("gain", limits.max_gain, default=min(1.0, limits.max_gain)),
            "max_linear_speed": at_most("max_linear_speed", limits.max_linear_speed),
            "max_angular_speed": at_most("max_angular_speed", limits.max_angular_speed),
        }

    def _command_payload(self, command: VelocityCommand, frame_id: str | None, hold: bool, gate: str = "none") -> dict:
        """A command always carries when it was issued, how long it is valid
        and a sequence number: a consumer must stop when it does not receive a
        newer valid command within `valid_for_ms`."""
        payload = asdict(command)
        payload.update({
            "schema_version": SCHEMA_VERSION,
            "hold": hold,
            "issued_at_ms": int(time.time() * 1000),
            "valid_for_ms": self.server.limits.valid_for_ms,
            "seq": self.server.next_sequence(),
            "frame_id": frame_id,
            # whether the safety gate of this service was in the path of this command ("passed" also for the zero command of a refusal)
            "gate": gate,
        })
        # the command is checked against the VelocityCommand contract before it is sent: one that does not fit is a bug of this service and goes to nobody.
        # (A frame id from an older caller that is not a plain identifier is kept as it came; the contract is checked without it.)
        checked = dict(payload)
        if checked["frame_id"] is not None and not IDENTIFIER.fullmatch(str(checked["frame_id"])):
            checked["frame_id"] = None
        validate_velocity_command(checked)
        return payload

    def _request_contract_ok(self, body: dict) -> bool:
        """A request that declares `schema_version` is checked against the VisualTargetRequest contract; with `--require-contract` one that does not declare it
        is refused. Writes the 400 itself and returns False when the request is not accepted."""
        try:
            declared = check_request_body(body)
        except ContractError as e:
            _write_error(self, 400, f"the request does not follow the VisualTargetRequest contract: {e}")
            return False
        if not declared and self.server.require_contract:
            _write_error(self, 400, "schema_version is required: this service only takes requests that follow the VisualTargetRequest contract")
            return False
        return True

    def _safety_state(self, body: dict) -> tuple[str, str | None]:
        client = self.server.safety_zones
        if client is not None:
            # the caller's own claim is ignored: the verdict is SAFETY-ZONES's, with the time it was reached
            state, signature, why = client.latest_verdict()
            if state is None:
                return "INHIBITED", why
            verifier = self.server.state_verifier
            if verifier is not None:
                # only a verdict that is signed, genuine, fresh and not replayed is acted on
                accepted, reason = verifier.check(state, signature)
                if not accepted:
                    return "INHIBITED", reason
            return resolve_safety_state(
                state, max_age_ms=self.server.limits.max_safety_age_ms, accept_legacy_string=False
            )
        return resolve_safety_state(
            body["safety_state"],
            max_age_ms=self.server.limits.max_safety_age_ms,
            accept_legacy_string=self.server.accept_legacy_safety_string,
        )

    def _data_age_ms(self, body: dict) -> float:
        """How old the detection is. With a captured_at_utc the service computes the age itself and never trusts
        a smaller one the caller declares; with SAFETY-ZONES configured the capture time is required."""
        declared = _number(body, "data_age_ms", None)
        stamp = body.get("captured_at_utc")
        if stamp is None:
            if self.server.safety_zones is not None or declared is None:
                raise KeyError("captured_at_utc" if self.server.safety_zones is not None else "data_age_ms")
            return declared
        if not isinstance(stamp, str):
            raise ValueError("captured_at_utc must be an ISO-8601 string")
        try:
            moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("captured_at_utc is not an ISO-8601 time") from None
        if moment.tzinfo is None:
            raise ValueError("captured_at_utc has no time zone")
        age_ms = (datetime.now(timezone.utc) - moment).total_seconds() * 1000.0
        if age_ms < -SAFETY_CLOCK_SKEW_MS:
            raise ValueError("captured_at_utc is in the future")
        age_ms = max(age_ms, 0.0)
        return age_ms if declared is None else max(age_ms, declared)

    # ---- sessions: the loop with memory (see session.py) ----

    def _handle_session_open(self, body: dict) -> None:
        try:
            effective = self._effective_limits(body)
            period = _number(body, "period_ms", DEFAULT_PERIOD_S * 1000.0) / 1000.0
            config = SessionConfig(
                gain=effective["gain"],  # type: ignore[arg-type]
                max_linear_speed=effective["max_linear_speed"],  # type: ignore[arg-type]
                max_angular_speed=effective["max_angular_speed"],  # type: ignore[arg-type]
                period_s=period,
                max_gain_period=_ceiling(body, "max_gain_period", DEFAULT_MAX_GAIN_PERIOD),
                filter_alpha=_number(body, "filter_alpha", DEFAULT_FILTER_ALPHA),
                hysteresis=_number(body, "hysteresis", DEFAULT_HYSTERESIS),
                vision_timeout_s=_number(body, "vision_timeout_ms", DEFAULT_VISION_TIMEOUT_S * 1000.0) / 1000.0,
                max_linear_acceleration=_number(body, "max_linear_acceleration", DEFAULT_MAX_LINEAR_ACCELERATION),
                max_angular_acceleration=_number(body, "max_angular_acceleration", DEFAULT_MAX_ANGULAR_ACCELERATION),
                linear_tolerance=_number(body, "linear_tol", 0.001),
                angular_tolerance=_number(body, "angular_tol", 0.01),
            )
        except (ValueError, TypeError) as e:
            _write_error(self, 400, str(e))
            return
        session_id = self.server.open_session(config)
        if session_id is None:
            _write_error(self, 429, f"the service already keeps {MAX_SESSIONS} sessions in use: close one first")
            return
        _write_json(self, 201, {"session_id": session_id, "config": asdict(config)})

    def _handle_session_step(self, session_id: str, action: str, body: dict) -> None:
        session = self.server.get_session(session_id)
        if session is None:
            _write_error(self, 404, "no such session")
            return
        now = time.monotonic()
        if action == "vision-lost":
            with self.server.session_lock(session_id):
                step = session.vision_lost(now)
            _write_json(self, 200, self._session_payload(step, None, session))
            return
        if action not in ("correct", "request"):
            _write_error(self, 404, "not found")
            return
        if action == "correct" and self._gate_required():
            return
        if action == "request" and not self._request_contract_ok(body):
            return
        poses = self._parse_poses(body)
        if poses is None:
            return
        current, target = poses
        frame_id = body.get("frame_id")
        try:
            if frame_id is not None and not isinstance(frame_id, str):
                raise ValueError("frame_id must be a string")
            outcome_info = None
            if action == "request":
                effective = self._effective_limits(body)
                safety_state, safety_note = self._safety_state(body)
                request = VisualTargetRequest(
                    current=current,
                    target=target,
                    frame_id=str(body["frame_id"]),
                    confidence=_number(body, "confidence", REQUIRED),
                    data_age_ms=self._data_age_ms(body),
                    safety_state=safety_state,
                    calibration_version=(str(body["calibration_version"]) if body.get("calibration_version") is not None else None),
                    calibration_age_days=_number(body, "calibration_age_days", None),
                )
                decision = authorize_correction(
                    request,
                    AuthorizationPolicy(
                        min_confidence=effective["min_confidence"],  # type: ignore[arg-type]
                        max_data_age_ms=effective["max_data_age_ms"],  # type: ignore[arg-type]
                        max_calibration_age_days=effective["max_calibration_age_days"],
                    ),
                    gain=session.config.gain,
                    max_linear_speed=session.config.max_linear_speed,
                    max_angular_speed=session.config.max_angular_speed,
                )
                accepted = decision.outcome is RequestOutcome.ACCEPTED
                reason = safety_note if (safety_note and not accepted and decision.outcome is RequestOutcome.INHIBITED) else decision.reason
                if accepted and not self.server.claim_frame(request.frame_id):
                    accepted, reason = False, f"frame '{request.frame_id}' was already used for a correction"
                # a decision that was acceptable but lost the claim on its frame is a rejection
                final = RequestOutcome.ACCEPTED if accepted else (decision.outcome if decision.outcome is not RequestOutcome.ACCEPTED else RequestOutcome.REJECTED)
                outcome_info = {"outcome": final.value, "reason": reason}
                if not accepted:
                    # a correction that is not authorised is a detection that cannot be used: the loop stops and restarts from rest
                    with self.server.session_lock(session_id):
                        step = session.vision_lost(now)
                    _write_json(self, 200, self._session_payload(step, frame_id, session, outcome_info))
                    return
            with self.server.session_lock(session_id):
                step = session.update(current, target, now)
        except KeyError as e:
            _write_error(self, 400, f"missing required field: {e}")
            return
        except (ValueError, TypeError) as e:
            _write_error(self, 400, str(e))
            return
        _write_json(self, 200, self._session_payload(step, frame_id, session, outcome_info))

    def _session_payload(self, step, frame_id, session: ServoSession, outcome_info: dict | None = None) -> dict:
        payload = {
            "state": step.state,
            "converged": step.converged,
            "error": asdict(step.error) if step.error is not None else None,
            "filtered_pose": asdict(step.filtered) if step.filtered is not None else None,
            "command": self._command_payload(step.command, frame_id, hold=step.state != "tracking" and step.state != "restarted",
                                             gate="passed" if outcome_info is not None else "none"),
            "updates": session.updates,
        }
        if outcome_info is not None:
            payload.update(outcome_info)
        return payload

    def _gate_required(self) -> bool:
        """With --gated-only the routes that take no safety state of SAFETY-ZONES are closed (writes the 403 and returns True)."""
        if not self.server.gated_only:
            return False
        _write_json(self, 403, {"error": "this service only answers requests that pass the safety gate (POST /request, or the request step of a session)", "code": "gate-required"})
        return True

    def _handle_correct(self, body: dict) -> None:
        if self._gate_required():
            return
        poses = self._parse_poses(body)
        if poses is None:
            return
        current, target = poses
        try:
            effective = self._effective_limits(body)
            frame_id = body.get("frame_id")
            if frame_id is not None and not isinstance(frame_id, str):
                raise ValueError("frame_id must be a string")
            error = compute_pose_error(current, target)
            command = compute_velocity_command(
                error, gain=effective["gain"],  # type: ignore[arg-type]
                max_linear_speed=effective["max_linear_speed"],
                max_angular_speed=effective["max_angular_speed"],
            )
            converged = is_converged(
                error,
                _number(body, "linear_tol", 0.001),
                _number(body, "angular_tol", 0.01),
            )
        except (ValueError, TypeError) as e:
            _write_error(self, 400, str(e))
            return
        # Inside the tolerance there is nothing left to correct: command zero.
        payload = self._command_payload(ZERO_COMMAND if converged else command, frame_id, hold=converged)
        _write_json(self, 200, {"error": asdict(error), "command": payload, "converged": converged})

    def _handle_ibvs(self, body: dict) -> None:
        """Image-based correction (ibvs.py): features in normalized image coordinates -> a camera-frame velocity, bounded like /correct."""
        if self._gate_required():
            return
        try:
            effective = self._effective_limits(body)
            frame_id = body.get("frame_id")
            if frame_id is not None and not isinstance(frame_id, str):
                raise ValueError("frame_id must be a string")
            command, rms = compute_ibvs_command(
                body["features"], body["desired"], body["depth"],
                gain=effective["gain"], damping=self.server.ibvs.damping,  # type: ignore[arg-type]
                max_linear_speed=effective["max_linear_speed"], max_angular_speed=effective["max_angular_speed"],
            )
            converged = rms <= _number(body, "feature_tol", 0.002)
        except KeyError as e:
            _write_error(self, 400, f"missing required field: {e}")
            return
        except (ValueError, TypeError) as e:
            _write_error(self, 400, str(e))
            return
        payload = self._command_payload(ZERO_COMMAND if converged else command, frame_id, hold=converged)
        _write_json(self, 200, {"feature_rms": rms, "command": payload, "converged": converged, "frame": "camera"})

    def _handle_request(self, body: dict) -> None:
        started = time.monotonic()
        if not self._request_contract_ok(body):
            return
        poses = self._parse_poses(body)
        if poses is None:
            return
        current, target = poses
        try:
            effective = self._effective_limits(body)
            safety_state, safety_note = self._safety_state(body)
            request = VisualTargetRequest(
                current=current,
                target=target,
                frame_id=str(body["frame_id"]),
                confidence=_number(body, "confidence", REQUIRED),
                data_age_ms=self._data_age_ms(body),
                safety_state=safety_state,
                calibration_version=(str(body["calibration_version"]) if body.get("calibration_version") is not None else None),
                calibration_age_days=_number(body, "calibration_age_days", None),
            )
            policy = AuthorizationPolicy(
                min_confidence=effective["min_confidence"],  # type: ignore[arg-type]
                max_data_age_ms=effective["max_data_age_ms"],  # type: ignore[arg-type]
                max_calibration_age_days=effective["max_calibration_age_days"],
            )
            decision = authorize_correction(
                request, policy,
                gain=effective["gain"],  # type: ignore[arg-type]
                max_linear_speed=effective["max_linear_speed"],
                max_angular_speed=effective["max_angular_speed"],
            )
            converged = (
                decision.error is not None
                and is_converged(decision.error, _number(body, "linear_tol", 0.001), _number(body, "angular_tol", 0.01))
            )
        except KeyError as e:
            _write_error(self, 400, f"missing required field: {e}")
            return
        except (ValueError, TypeError) as e:
            _write_error(self, 400, str(e))
            return

        outcome, reason = decision.outcome, decision.reason
        if safety_note and outcome is RequestOutcome.INHIBITED:
            reason = safety_note
        if outcome is RequestOutcome.ACCEPTED and not self.server.claim_frame(request.frame_id):
            # the same visual frame must never be turned into a second command
            outcome = RequestOutcome.REJECTED
            reason = f"frame '{request.frame_id}' was already used for a correction"
        accepted = outcome is RequestOutcome.ACCEPTED
        if accepted and not converged and decision.command is not None:
            command = self._command_payload(decision.command, request.frame_id, hold=False, gate="passed")
        else:
            # not authorised, or nothing left to correct: an explicit zero
            # command, never "no command", so the consumer stops
            command = self._command_payload(ZERO_COMMAND, request.frame_id, hold=True, gate="passed")
        if self.server.servo_log.enabled:
            self.server.servo_log.write(make_record(
                issued_at_ms=command["issued_at_ms"], frame_id=request.frame_id, outcome=outcome.value, reason=reason,
                linear_error=decision.error.linear_norm if decision.error is not None else None,
                angular_error=decision.error.angular_norm if decision.error is not None else None,
                command=command, converged=bool(converged) if accepted else False,
                decision_ms=(time.monotonic() - started) * 1000.0,
            ))
        _write_json(self, 200, {
            "outcome": outcome.value,
            "reason": reason,
            "error": asdict(decision.error) if decision.error is not None else None,
            "command": command,
            "converged": bool(converged) if accepted else False,
        })


class VisualServoingServer(ThreadingHTTPServer):

    health_open: bool = False  # GET /health answers only when the operator opens it (health_route.py)
    identity_key: bytes | None = None  # the signing key of HYDRA-UMC-SERVER, when the operator turned its identity on (server_identity.py)
    def __init__(
        self,
        address: tuple[str, int],
        role: str,
        limits: ServoLimits | None = None,
        token: str = "",
        accept_legacy_safety_string: bool | None = None,
        safety_zones: SafetyZonesClient | None = None,
        ibvs: IbvsPolicy | None = None,
        servo_log: ServoLogPolicy | None = None,
        state_verifier: StateVerifier | None = None,
        require_contract: bool = False,
        gated_only: bool = False,
    ) -> None:
        super().__init__(address, Handler)
        # when set, /correct, /ibvs/correct and the correct step of a session answer 403 (gate-required): only the routes with the safety state remain; off by default
        self.gated_only = gated_only
        # when set, /request and the session request step only take messages that declare schema_version and follow the contract; off by default
        self.require_contract = require_contract
        # when set, the verdict of SAFETY-ZONES must carry a valid signature (state_verification.py); off by default
        self.state_verifier = state_verifier
        # one JSON line per decided correction for tuning offline (servo_log.py); writes nothing by default
        self.servo_log = ServoLog(servo_log or ServoLogPolicy())
        # the image-based law (ibvs.py); POST /ibvs/correct answers 404 unless it is enabled
        self.ibvs = ibvs or IbvsPolicy()
        # when set, the safety state is asked of SAFETY-ZONES and what the caller says is ignored
        self.safety_zones = safety_zones
        self.accept_legacy_safety_string = (
            DEFAULT_ACCEPT_LEGACY_SAFETY_STRING if accept_legacy_safety_string is None else accept_legacy_safety_string
        )
        # empty means no token (loopback only; see access.py)
        self.token = token
        self.role = role
        self.limits = limits or ServoLimits()
        self._state_lock = threading.Lock()
        self._sequence = 0
        self._last_frame_id: str | None = None
        self._sessions: dict[str, tuple[ServoSession, threading.Lock, list[float]]] = {}

    # ---- sessions ----
    def open_session(self, config: SessionConfig) -> str | None:
        """A new session id, or None when the limit is reached with every session still in use."""
        now = time.monotonic()
        with self._state_lock:
            for stale in [sid for sid, (_, _, used) in self._sessions.items() if now - used[0] > SESSION_IDLE_SECONDS]:
                del self._sessions[stale]
            if len(self._sessions) >= MAX_SESSIONS:
                return None
            session_id = secrets.token_hex(8)
            self._sessions[session_id] = (ServoSession(config), threading.Lock(), [now])
            return session_id

    def get_session(self, session_id: str) -> ServoSession | None:
        with self._state_lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                return None
            entry[2][0] = time.monotonic()
            return entry[0]

    def session_lock(self, session_id: str) -> threading.Lock:
        with self._state_lock:
            entry = self._sessions.get(session_id)
            return entry[1] if entry is not None else threading.Lock()

    def drop_session(self, session_id: str) -> bool:
        with self._state_lock:
            return self._sessions.pop(session_id, None) is not None

    def next_sequence(self) -> int:
        with self._state_lock:
            self._sequence += 1
            return self._sequence

    def claim_frame(self, frame_id: str) -> bool:
        """False when this frame already produced the previous accepted command."""
        with self._state_lock:
            if frame_id == self._last_frame_id:
                return False
            self._last_frame_id = frame_id
            return True
