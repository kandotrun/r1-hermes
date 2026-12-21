import pytest

from r1_hermes import adapter as adapter_module
from r1_hermes import cli

from .token_fixtures import STRONG_GATEWAY_TOKEN

WILDCARD_IPV4 = ".".join(("0", "0", "0", "0"))


class FakeProbeClient:
    calls = []

    def __init__(
        self,
        *,
        url,
        token,
        device_id,
        timeout_seconds,
        connect_method="connect",
        dump_frames=False,
        frame_sink=None,
    ):
        self.calls.append(
            {
                "url": url,
                "token": token,
                "device_id": device_id,
                "timeout_seconds": timeout_seconds,
                "connect_method": connect_method,
                "dump_frames": dump_frames,
                "frame_sink": frame_sink is not None,
            }
        )

    async def send_message(self, message, *, session_key="main"):
        self.calls.append({"message": message, "session_key": session_key})
        return type(
            "ProbeResult",
            (),
            {"response_text": "probe ok", "run_id": "run-1", "device_token": "device-secret"},
        )()


def test_probe_command_sends_message_without_printing_device_token(monkeypatch, capsys):
    FakeProbeClient.calls = []
    monkeypatch.setattr(cli, "R1ProbeClient", FakeProbeClient)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "probe",
            "--url",
            "ws://127.0.0.1:18789/",
            "--device-id",
            "r1-test",
            "--session-key",
            "main",
            "--message",
            "hello",
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "probe ok" in out
    assert "device-secret" not in out
    assert FakeProbeClient.calls == [
        {
            "url": "ws://127.0.0.1:18789/",
            "token": STRONG_GATEWAY_TOKEN,
            "device_id": "r1-test",
            "timeout_seconds": 30.0,
            "connect_method": "connect",
            "dump_frames": False,
            "frame_sink": True,
        },
        {"message": "hello", "session_key": "main"},
    ]


def test_probe_command_accepts_gateway_connect_variant(monkeypatch, capsys):
    FakeProbeClient.calls = []
    monkeypatch.setattr(cli, "R1ProbeClient", FakeProbeClient)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "probe",
            "--url",
            "ws://127.0.0.1:18789/",
            "--connect-method",
            "gateway.connect",
            "--message",
            "hello",
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "probe ok" in out
    assert FakeProbeClient.calls[0]["connect_method"] == "gateway.connect"


def test_probe_command_enables_safe_frame_dump(monkeypatch, capsys):
    FakeProbeClient.calls = []
    monkeypatch.setattr(cli, "R1ProbeClient", FakeProbeClient)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "probe",
            "--url",
            "ws://127.0.0.1:18789/",
            "--dump-frames",
            "--message",
            "hello",
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "probe ok" in out
    assert FakeProbeClient.calls[0]["dump_frames"] is True
    assert FakeProbeClient.calls[0]["frame_sink"] is True


def test_probe_command_requires_token(monkeypatch):
    monkeypatch.delenv("R1_HERMES_GATEWAY_TOKEN", raising=False)
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "probe", "--url", "ws://127.0.0.1:18789/", "--message", "hello"],
    )

    with pytest.raises(SystemExit, match="--token or R1_HERMES_GATEWAY_TOKEN is required"):
        cli.main()


def test_probe_command_rejects_weak_token_without_echoing_value(monkeypatch):
    weak_token = "gateway-secret"
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", weak_token)
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "probe", "--url", "ws://127.0.0.1:18789/", "--message", "hello"],
    )

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    error = str(exc_info.value)
    assert "gateway token strength" in error
    assert "token_urlsafe(32)" in error
    assert weak_token not in error


def test_server_command_reads_unauthenticated_limit_env(monkeypatch, tmp_path):
    created = []

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            created.append({"config": config, "message_handler": message_handler})

    async def fake_run_forever(adapter, *, ready_file=None):
        created.append({"adapter": adapter, "ready_file": ready_file})

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setenv("R1_HERMES_UNAUTHENTICATED_CONNECTION_LIMIT", "3")
    monkeypatch.setenv("R1_HERMES_UNAUTHENTICATED_ATTEMPT_LIMIT", "4")
    monkeypatch.setenv("R1_HERMES_UNAUTHENTICATED_ATTEMPT_WINDOW_SECONDS", "5")
    monkeypatch.setenv("R1_HERMES_UNAUTHENTICATED_COOLDOWN_SECONDS", "6")
    monkeypatch.setenv("R1_HERMES_AUTHENTICATED_CONNECTION_LIMIT", "7")
    monkeypatch.setenv("R1_HERMES_AUTHENTICATED_PER_DEVICE_CONNECTION_LIMIT", "2")
    monkeypatch.setenv("R1_HERMES_AUTHENTICATED_IDLE_TIMEOUT_SECONDS", "15")
    monkeypatch.setenv("R1_HERMES_AUTHENTICATED_MAX_LIFETIME_SECONDS", "120")
    monkeypatch.setenv("R1_HERMES_DEVICE_TOKEN_MAX_AGE_SECONDS", "60")
    monkeypatch.setenv("R1_HERMES_DEVICE_TOKEN_IDLE_TIMEOUT_SECONDS", "30")
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "serve",
            "--state-dir",
            str(tmp_path),
            "--host",
            "127.0.0.1",
            "--port",
            "18789",
        ],
    )

    cli.main()

    config = created[0]["config"]
    assert config.gateway_token == STRONG_GATEWAY_TOKEN
    assert config.host == "127.0.0.1"
    assert config.port == 18789
    assert config.unauthenticated_connection_limit == 3
    assert config.unauthenticated_attempt_limit == 4
    assert config.unauthenticated_attempt_window_seconds == 5
    assert config.unauthenticated_cooldown_seconds == 6
    assert config.authenticated_connection_limit == 7
    assert config.authenticated_per_device_connection_limit == 2
    assert config.authenticated_idle_timeout_seconds == 15
    assert config.authenticated_max_lifetime_seconds == 120
    assert config.device_token_max_age_seconds == 60
    assert config.device_token_idle_timeout_seconds == 30


def test_server_command_reads_allowed_device_ids_from_env(monkeypatch, tmp_path):
    created = []

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            created.append({"config": config, "message_handler": message_handler})

    async def fake_run_forever(adapter, *, ready_file=None):
        created.append({"adapter": adapter, "ready_file": ready_file})

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setenv("R1_HERMES_ALLOWED_DEVICE_IDS", "r1-env-a, r1-env-b\nr1-env-c")
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "serve", "--state-dir", str(tmp_path)],
    )

    cli.main()

    config = created[0]["config"]
    assert config.allowed_device_ids == frozenset({"r1-env-a", "r1-env-b", "r1-env-c"})


def test_server_command_allows_repeatable_allowed_device_id_cli(monkeypatch, tmp_path):
    created = []

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            created.append({"config": config, "message_handler": message_handler})

    async def fake_run_forever(adapter, *, ready_file=None):
        created.append({"adapter": adapter, "ready_file": ready_file})

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setenv("R1_HERMES_ALLOWED_DEVICE_IDS", "r1-env-ignored")
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
            "--allowed-device-id",
            "r1-cli-a",
            "--allowed-device-id",
            "r1-cli-b",
        ],
    )

    cli.main()

    config = created[0]["config"]
    assert config.allowed_device_ids == frozenset({"r1-cli-a", "r1-cli-b"})


def test_server_command_reads_health_privacy_env(monkeypatch, tmp_path):
    created = []

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            created.append({"config": config, "message_handler": message_handler})

    async def fake_run_forever(adapter, *, ready_file=None):
        created.append({"adapter": adapter, "ready_file": ready_file})

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setenv("R1_HERMES_ALLOW_REMOTE_HEALTH", "1")
    monkeypatch.setenv("R1_HERMES_HEALTH_DIAGNOSTICS", "1")
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "serve", "--state-dir", str(tmp_path)],
    )

    cli.main()

    config = created[0]["config"]
    assert config.allow_remote_health is True
    assert config.health_diagnostics is True


def test_server_command_rejects_wildcard_bind_without_explicit_opt_in(monkeypatch, tmp_path):
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "serve",
            "--state-dir",
            str(tmp_path),
            "--host",
            WILDCARD_IPV4,
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    error = str(exc_info.value)
    assert "Refusing wildcard bind host" in error
    assert "--allow-public-bind" in error
    assert "Tailscale" in error
    assert "reverse proxy with mTLS" in error
    assert "127.0.0.1" in error


def test_server_command_rejects_weak_gateway_token_without_echoing_value(
    monkeypatch,
    tmp_path,
):
    weak_token = "passwordpasswordpasswordpassword"
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", weak_token)
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "serve", "--state-dir", str(tmp_path)],
    )

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    error = str(exc_info.value)
    assert "gateway token strength" in error
    assert "token_urlsafe(32)" in error
    assert weak_token not in error


def test_server_command_allows_wildcard_bind_with_explicit_flag(monkeypatch, tmp_path):
    captured = []

    async def fake_run_forever(adapter, *, ready_file=None):
        captured.append({"config": adapter.config, "ready_file": ready_file})

    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "serve",
            "--state-dir",
            str(tmp_path),
            "--host",
            WILDCARD_IPV4,
            "--allow-public-bind",
        ],
    )

    cli.main()

    assert captured[0]["config"].host == WILDCARD_IPV4
    assert captured[0]["config"].allow_public_bind is True


def test_server_command_allows_wildcard_bind_with_env_opt_in(monkeypatch, tmp_path):
    captured = []

    async def fake_run_forever(adapter, *, ready_file=None):
        captured.append(adapter.config)

    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setenv("R1_HERMES_ALLOW_PUBLIC_BIND", "1")
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "serve",
            "--state-dir",
            str(tmp_path),
            "--host",
            "::",
        ],
    )

    cli.main()

    assert captured[0].host == "::"
    assert captured[0].allow_public_bind is True


def test_payload_command_rejects_weak_token_without_echoing_value(monkeypatch):
    weak_token = "DUMMY_GATEWAY_TOKEN_DO_NOT_USE"
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", weak_token)
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "payload", "--host", "100.64.0.1"],
    )

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    error = str(exc_info.value)
    assert "gateway token strength" in error
    assert "token_urlsafe(32)" in error
    assert weak_token not in error


def test_qr_command_does_not_print_payload_without_explicit_flag(monkeypatch, capsys, tmp_path):
    dummy_gateway_token = STRONG_GATEWAY_TOKEN
    written = []

    def fake_write_qr_png(payload, output_path, *, overwrite=False):
        written.append({"payload": payload, "output_path": output_path, "overwrite": overwrite})
        return output_path

    monkeypatch.setattr(cli, "write_qr_png", fake_write_qr_png)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", dummy_gateway_token)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "qr",
            "--host",
            "100.64.0.1",
            "--output",
            str(tmp_path / "pairing.png"),
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "Wrote secret QR PNG:" in out
    assert dummy_gateway_token not in out
    assert '"token"' not in out
    assert written == [
        {
            "payload": (
                '{"type":"clawdbot-gateway","version":1,"ips":["100.64.0.1"],'
                f'"port":18789,"token":"{dummy_gateway_token}","protocol":"ws"}}'
            ),
            "output_path": tmp_path / "pairing.png",
            "overwrite": False,
        }
    ]


def test_qr_command_prints_payload_only_with_explicit_flag(monkeypatch, capsys, tmp_path):
    dummy_gateway_token = STRONG_GATEWAY_TOKEN

    def fake_write_qr_png(payload, output_path, *, overwrite=False):
        return output_path

    monkeypatch.setattr(cli, "write_qr_png", fake_write_qr_png)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", dummy_gateway_token)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "qr",
            "--host",
            "100.64.0.1",
            "--output",
            str(tmp_path / "pairing.png"),
            "--print-payload",
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert f'"token":"{dummy_gateway_token}"' in out


def test_qr_command_rejects_weak_token_without_echoing_value(monkeypatch, tmp_path):
    weak_token = "12345678901234567890123456789012"
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", weak_token)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "qr",
            "--host",
            "100.64.0.1",
            "--output",
            str(tmp_path / "pairing.png"),
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    error = str(exc_info.value)
    assert "gateway token strength" in error
    assert "token_urlsafe(32)" in error
    assert weak_token not in error


def test_revoke_command_removes_device_from_state(monkeypatch, capsys, tmp_path):
    now_ms = 1_000_000
    monkeypatch.setattr(adapter_module, "_now_ms", lambda: now_ms)
    state = cli.DeviceState(tmp_path)
    state.issue_device_token("r1-test")

    now_ms = 1_001_000
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "revoke", "--state-dir", str(tmp_path), "--device-id", "r1-test"],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "Revoked device: r1-test" in out
    assert "r1-test" not in cli.DeviceState(tmp_path).devices


def test_revoke_all_command_removes_all_devices(monkeypatch, capsys, tmp_path):
    state = cli.DeviceState(tmp_path)
    token_a = state.issue_device_token("r1-a")
    token_b = state.issue_device_token("r1-b")
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "revoke", "--state-dir", str(tmp_path), "--all"],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "Revoked 2 device(s): r1-a, r1-b" in out
    assert token_a not in out
    assert token_b not in out
    assert cli.DeviceState(tmp_path).devices == {}


def test_revoke_all_command_is_idempotent_with_empty_state(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "revoke", "--state-dir", str(tmp_path), "--all"],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "No paired devices found; state unchanged." in out
    assert cli.DeviceState(tmp_path).devices == {}


def test_revoke_all_dry_run_lists_device_ids_without_changing_state(
    monkeypatch, capsys, tmp_path
):
    state = cli.DeviceState(tmp_path)
    token_a = state.issue_device_token("r1-a")
    token_b = state.issue_device_token("r1-b")
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "revoke", "--state-dir", str(tmp_path), "--all", "--dry-run"],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "Would revoke 2 device(s): r1-a, r1-b" in out
    assert token_a not in out
    assert token_b not in out
    assert sorted(cli.DeviceState(tmp_path).devices) == ["r1-a", "r1-b"]


def test_revoke_command_fails_for_unknown_device(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "revoke", "--state-dir", str(tmp_path), "--device-id", "missing"],
    )

    with pytest.raises(SystemExit, match="device not found: missing"):
        cli.main()


def test_cleanup_command_prunes_expired_devices_without_printing_tokens(
    monkeypatch,
    capsys,
    tmp_path,
):
    now_ms = 1_000_000
    monkeypatch.setattr(adapter_module, "_now_ms", lambda: now_ms)
    state = cli.DeviceState(
        tmp_path,
        device_token_max_age_seconds=60,
        device_token_idle_timeout_seconds=0,
    )
    old_token = state.issue_device_token("r1-old")

    now_ms = 1_050_000
    fresh_token = state.issue_device_token("r1-fresh")

    now_ms = 1_061_000
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "cleanup",
            "--state-dir",
            str(tmp_path),
            "--device-token-max-age-seconds",
            "60",
            "--device-token-idle-timeout-seconds",
            "0",
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "Pruned expired devices: 1" in out
    assert old_token not in out
    assert fresh_token not in out
    remaining = cli.DeviceState(
        tmp_path,
        device_token_max_age_seconds=60,
        device_token_idle_timeout_seconds=0,
    ).devices
    assert set(remaining) == {"r1-fresh"}


def test_rotate_command_updates_env_file_and_revokes_all_without_printing_token(
    monkeypatch, capsys, tmp_path
):
    state = cli.DeviceState(tmp_path / "state")
    device_token = state.issue_device_token("r1-a")
    env_file = tmp_path / "r1-hermes.env"
    env_file.write_text(
        "R1_HERMES_GATEWAY_TOKEN=old-dummy-gateway-token\nR1_HERMES_HOST=127.0.0.1\n"
    )
    env_file.chmod(0o600)
    monkeypatch.setattr(cli.secrets, "token_urlsafe", lambda _n: "new-dummy-gateway-token")
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "rotate",
            "--state-dir",
            str(tmp_path / "state"),
            "--env-file",
            str(env_file),
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "Rotated gateway token in" in out
    assert "Revoked 1 device(s): r1-a" in out
    assert "new-dummy-gateway-token" not in out
    assert device_token not in out
    assert "R1_HERMES_GATEWAY_TOKEN=new-dummy-gateway-token" in env_file.read_text()
    assert cli.DeviceState(tmp_path / "state").devices == {}


def test_rotate_command_requires_token_destination_without_dry_run(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "rotate", "--state-dir", str(tmp_path)],
    )

    with pytest.raises(SystemExit, match="--env-file or --print-token is required"):
        cli.main()


def test_rotate_dry_run_does_not_update_env_or_state(monkeypatch, capsys, tmp_path):
    state = cli.DeviceState(tmp_path / "state")
    device_token = state.issue_device_token("r1-a")
    env_file = tmp_path / "r1-hermes.env"
    env_file.write_text("R1_HERMES_GATEWAY_TOKEN=old-dummy-gateway-token\n")
    env_file.chmod(0o600)
    monkeypatch.setattr(cli.secrets, "token_urlsafe", lambda _n: "new-dummy-gateway-token")
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "rotate",
            "--state-dir",
            str(tmp_path / "state"),
            "--env-file",
            str(env_file),
            "--dry-run",
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "Would generate a new gateway token" in out
    assert "Would revoke 1 device(s): r1-a" in out
    assert "new-dummy-gateway-token" not in out
    assert device_token not in out
    assert "old-dummy-gateway-token" in env_file.read_text()
    assert sorted(cli.DeviceState(tmp_path / "state").devices) == ["r1-a"]


def test_rotate_print_token_is_explicitly_labeled(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(cli.secrets, "token_urlsafe", lambda _n: "new-dummy-gateway-token")
    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "rotate", "--state-dir", str(tmp_path), "--print-token"],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "NEW R1_HERMES_GATEWAY_TOKEN (SECRET): new-dummy-gateway-token" in out
    assert "No paired devices found; state unchanged." in out


def test_serve_command_passes_concurrency_options(monkeypatch, tmp_path):
    captured = {}

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            captured["config"] = config
            captured["message_handler"] = message_handler

    async def fake_run_forever(adapter, *, ready_file=None):
        captured["adapter"] = adapter
        captured["ready_file"] = ready_file

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "serve",
            "--state-dir",
            str(tmp_path),
            "--global-concurrency",
            "5",
            "--per-device-concurrency",
            "2",
            "--idempotency-cache-max-entries",
            "11",
            "--idempotency-cache-ttl-seconds",
            "22",
            "--authenticated-connection-limit",
            "4",
            "--authenticated-per-device-connection-limit",
            "1",
            "--authenticated-idle-timeout-seconds",
            "30",
            "--authenticated-max-lifetime-seconds",
            "600",
            "--outbound-text-max-chars",
            "333",
            "--outbound-event-max-bytes",
            "4444",
        ],
    )

    cli.main()

    assert captured["config"].global_concurrency == 5
    assert captured["config"].per_device_concurrency == 2
    assert captured["config"].idempotency_cache_max_entries == 11
    assert captured["config"].idempotency_cache_ttl_seconds == 22
    assert captured["config"].authenticated_connection_limit == 4
    assert captured["config"].authenticated_per_device_connection_limit == 1
    assert captured["config"].authenticated_idle_timeout_seconds == 30
    assert captured["config"].authenticated_max_lifetime_seconds == 600
    assert captured["config"].outbound_text_max_chars == 333
    assert captured["config"].outbound_event_max_bytes == 4444


def test_hermes_command_reads_concurrency_from_env(monkeypatch, tmp_path):
    captured = {}

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            captured["config"] = config
            captured["message_handler"] = message_handler

    async def fake_run_forever(adapter, *, ready_file=None):
        captured["adapter"] = adapter
        captured["ready_file"] = ready_file

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setenv("R1_HERMES_GLOBAL_CONCURRENCY", "6")
    monkeypatch.setenv("R1_HERMES_PER_DEVICE_CONCURRENCY", "3")
    monkeypatch.setenv("R1_HERMES_IDEMPOTENCY_CACHE_MAX_ENTRIES", "44")
    monkeypatch.setenv("R1_HERMES_IDEMPOTENCY_CACHE_TTL_SECONDS", "55")
    monkeypatch.setenv("R1_HERMES_CHAT_RUN_TIMEOUT_SECONDS", "240")
    monkeypatch.setenv("R1_HERMES_CHAT_HEARTBEAT_INTERVAL_SECONDS", "8")
    monkeypatch.setenv("R1_HERMES_AUTHENTICATED_CONNECTION_LIMIT", "9")
    monkeypatch.setenv("R1_HERMES_AUTHENTICATED_PER_DEVICE_CONNECTION_LIMIT", "4")
    monkeypatch.setenv("R1_HERMES_AUTHENTICATED_IDLE_TIMEOUT_SECONDS", "45")
    monkeypatch.setenv("R1_HERMES_AUTHENTICATED_MAX_LIFETIME_SECONDS", "900")
    monkeypatch.setenv("R1_HERMES_OUTBOUND_TEXT_MAX_CHARS", "777")
    monkeypatch.setenv("R1_HERMES_OUTBOUND_EVENT_MAX_BYTES", "8888")
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
        ],
    )

    cli.main()

    assert captured["config"].global_concurrency == 6
    assert captured["config"].per_device_concurrency == 3
    assert captured["config"].idempotency_cache_max_entries == 44
    assert captured["config"].idempotency_cache_ttl_seconds == 55
    assert captured["config"].chat_run_timeout_seconds == 240
    assert captured["config"].chat_heartbeat_interval_seconds == 8
    assert captured["config"].authenticated_connection_limit == 9
    assert captured["config"].authenticated_per_device_connection_limit == 4
    assert captured["config"].authenticated_idle_timeout_seconds == 45
    assert captured["config"].authenticated_max_lifetime_seconds == 900
    assert captured["config"].outbound_text_max_chars == 777
    assert captured["config"].outbound_event_max_bytes == 8888
    assert isinstance(captured["message_handler"], cli.HermesCliRunner)
    assert captured["message_handler"].timeout_seconds == 240
    assert captured["message_handler"].output_max_chars == 777


def test_hermes_command_timeout_flag_configures_gateway_and_runner(monkeypatch, tmp_path):
    captured = {}

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            captured["config"] = config
            captured["message_handler"] = message_handler

    async def fake_run_forever(adapter, *, ready_file=None):
        captured["adapter"] = adapter
        captured["ready_file"] = ready_file

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
            "--timeout",
            "90",
            "--heartbeat-interval",
            "3",
        ],
    )

    cli.main()

    assert captured["config"].chat_run_timeout_seconds == 90
    assert captured["config"].chat_heartbeat_interval_seconds == 3
    assert isinstance(captured["message_handler"], cli.HermesCliRunner)
    assert captured["message_handler"].timeout_seconds == 90


def test_hermes_command_outbound_cap_flags_configure_gateway_and_runner(monkeypatch, tmp_path):
    captured = {}

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            captured["config"] = config
            captured["message_handler"] = message_handler

    async def fake_run_forever(adapter, *, ready_file=None):
        captured["adapter"] = adapter
        captured["ready_file"] = ready_file

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
            "--outbound-text-max-chars",
            "321",
            "--outbound-event-max-bytes",
            "6543",
        ],
    )

    cli.main()

    assert captured["config"].outbound_text_max_chars == 321
    assert captured["config"].outbound_event_max_bytes == 6543
    assert isinstance(captured["message_handler"], cli.HermesCliRunner)
    assert captured["message_handler"].output_max_chars == 321


def test_hermes_command_allows_safe_and_web_toolsets(monkeypatch, tmp_path):
    captured = {}

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            captured["config"] = config
            captured["message_handler"] = message_handler

    async def fake_run_forever(adapter, *, ready_file=None):
        captured["adapter"] = adapter
        captured["ready_file"] = ready_file

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
            "--toolsets",
            "safe,web",
        ],
    )

    cli.main()

    assert isinstance(captured["message_handler"], cli.HermesCliRunner)
    assert captured["message_handler"].toolsets == "safe,web"
    assert captured["message_handler"].allow_high_impact_toolsets is False


def test_hermes_command_rejects_high_impact_toolsets_without_override(
    monkeypatch,
    tmp_path,
):
    created = []

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            created.append({"config": config, "message_handler": message_handler})

    async def fake_run_forever(adapter, *, ready_file=None):
        created.append({"adapter": adapter, "ready_file": ready_file})

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
            "--toolsets",
            "terminal,file",
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    error = str(exc_info.value)
    assert "high-impact Hermes toolsets" in error
    assert "terminal" in error
    assert "file" in error
    assert "--allow-high-impact-toolsets" in error
    assert STRONG_GATEWAY_TOKEN not in error
    assert created == []


def test_hermes_command_rejects_high_impact_toolsets_from_env_without_override(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setenv("R1_HERMES_TOOLSETS", "terminal,file")
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    error = str(exc_info.value)
    assert "high-impact Hermes toolsets" in error
    assert "terminal" in error
    assert "file" in error
    assert STRONG_GATEWAY_TOKEN not in error


def test_hermes_command_allows_high_impact_toolsets_with_explicit_flag(
    monkeypatch,
    tmp_path,
):
    captured = {}

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            captured["config"] = config
            captured["message_handler"] = message_handler

    async def fake_run_forever(adapter, *, ready_file=None):
        captured["adapter"] = adapter
        captured["ready_file"] = ready_file

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
            "--toolsets",
            "terminal,file",
            "--allow-high-impact-toolsets",
        ],
    )

    cli.main()

    assert isinstance(captured["message_handler"], cli.HermesCliRunner)
    assert captured["message_handler"].toolsets == "terminal,file"
    assert captured["message_handler"].allow_high_impact_toolsets is True


def test_hermes_command_allows_high_impact_toolsets_with_env_override(
    monkeypatch,
    tmp_path,
):
    captured = {}

    class FakeAdapter:
        def __init__(self, config, *, message_handler):
            captured["config"] = config
            captured["message_handler"] = message_handler

    async def fake_run_forever(adapter, *, ready_file=None):
        captured["adapter"] = adapter
        captured["ready_file"] = ready_file

    monkeypatch.setattr(cli, "R1HermesAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "_run_forever", fake_run_forever)
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setenv("R1_HERMES_TOOLSETS", "terminal,file")
    monkeypatch.setenv("R1_HERMES_ALLOW_HIGH_IMPACT_TOOLSETS", "1")
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "hermes",
            "--state-dir",
            str(tmp_path),
        ],
    )

    cli.main()

    assert isinstance(captured["message_handler"], cli.HermesCliRunner)
    assert captured["message_handler"].toolsets == "terminal,file"
    assert captured["message_handler"].allow_high_impact_toolsets is True


def test_server_command_reports_invalid_concurrency_without_traceback(monkeypatch, tmp_path):
    monkeypatch.setenv("R1_HERMES_GATEWAY_TOKEN", STRONG_GATEWAY_TOKEN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "serve",
            "--state-dir",
            str(tmp_path),
            "--global-concurrency",
            "0",
        ],
    )

    with pytest.raises(SystemExit, match="global_concurrency must be at least 1"):
        cli.main()


@pytest.mark.parametrize("timeout", ["nan", "inf", "0", "-1"])
def test_hermes_timeout_reports_usage_error_without_traceback(monkeypatch, capsys, timeout):
    monkeypatch.setattr("sys.argv", ["r1-hermes", "hermes", "--timeout", timeout])
    monkeypatch.delenv("R1_HERMES_GATEWAY_TOKEN", raising=False)
    with pytest.raises(SystemExit) as exc_info:
        cli.main()
    assert exc_info.value.code == 2
    assert "--timeout must be finite and positive" in capsys.readouterr().err


@pytest.mark.parametrize(
    "token",
    [
        f"-{STRONG_GATEWAY_TOKEN}",
        f"--{STRONG_GATEWAY_TOKEN}",
        f"-h{STRONG_GATEWAY_TOKEN}",
    ],
)
def test_qr_command_accepts_leading_hyphen_cli_tokens(monkeypatch, capsys, tmp_path, token):
    written = []

    def fake_write_qr_png(payload, output_path, *, overwrite=False):
        written.append({"payload": payload, "output_path": output_path, "overwrite": overwrite})
        return output_path

    monkeypatch.delenv("R1_HERMES_GATEWAY_TOKEN", raising=False)
    monkeypatch.setattr(cli, "write_qr_png", fake_write_qr_png)
    output_path = tmp_path / "pairing.png"
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "qr",
            "--host",
            "127.0.0.1",
            "--port",
            "18789",
            "--protocol",
            "ws",
            "--token",
            token,
            "--output",
            str(output_path),
        ],
    )

    cli.main()

    out = capsys.readouterr().out
    assert "Wrote secret QR PNG:" in out
    assert token not in out
    assert written == [
        {
            "payload": (
                '{"type":"clawdbot-gateway","version":1,"ips":["127.0.0.1"],'
                f'"port":18789,"token":"{token}","protocol":"ws"}}'
            ),
            "output_path": output_path,
            "overwrite": False,
        }
    ]


@pytest.mark.parametrize("token", [f"-{STRONG_GATEWAY_TOKEN}", f"--{STRONG_GATEWAY_TOKEN}"])
def test_payload_probe_and_doctor_accept_leading_hyphen_cli_tokens(
    monkeypatch, capsys, tmp_path, token
):
    monkeypatch.delenv("R1_HERMES_GATEWAY_TOKEN", raising=False)

    monkeypatch.setattr(
        "sys.argv",
        ["r1-hermes", "payload", "--host", "127.0.0.1", "--token", token],
    )
    cli.main()
    assert f'"token":"{token}"' in capsys.readouterr().out

    FakeProbeClient.calls = []
    monkeypatch.setattr(cli, "R1ProbeClient", FakeProbeClient)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "probe",
            "--url",
            "ws://127.0.0.1:18789/",
            "--token",
            token,
            "--message",
            "hello",
        ],
    )
    cli.main()
    assert FakeProbeClient.calls[0]["token"] == token
    assert "probe ok" in capsys.readouterr().out

    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "doctor",
            "--state-dir",
            str(tmp_path / "state"),
            "--skip-hermes-smoke",
            "--token",
            token,
        ],
    )
    cli.main()
    doctor_out = capsys.readouterr().out
    assert "[PASS] R1_HERMES_GATEWAY_TOKEN: present; value redacted and not printed" in doctor_out
    assert token not in doctor_out


@pytest.mark.parametrize(
    "following",
    ["--output", "--out", "--host", "-h", "--", "--output=out.png"],
)
def test_missing_token_before_known_flag_still_errors(monkeypatch, capsys, tmp_path, following):
    monkeypatch.delenv("R1_HERMES_GATEWAY_TOKEN", raising=False)
    argv = ["r1-hermes", "qr", "--host", "127.0.0.1", "--token", following]
    if following not in {"--output", "--out", "--output=out.png"}:
        argv.extend(["--output", str(tmp_path / "pairing.png")])
    elif following in {"--output", "--out"}:
        argv.append(str(tmp_path / "pairing.png"))
    monkeypatch.setattr("sys.argv", argv)

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    assert exc_info.value.code == 2
    assert "argument --token: expected one argument" in capsys.readouterr().err


def test_weak_leading_hyphen_cli_token_is_rejected_without_echoing_value(monkeypatch, tmp_path):
    weak_token = "-weak-token-123"
    monkeypatch.delenv("R1_HERMES_GATEWAY_TOKEN", raising=False)
    monkeypatch.setattr(
        "sys.argv",
        [
            "r1-hermes",
            "qr",
            "--host",
            "127.0.0.1",
            "--token",
            weak_token,
            "--output",
            str(tmp_path / "pairing.png"),
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        cli.main()

    error = str(exc_info.value)
    assert "gateway token strength" in error
    assert weak_token not in error


def test_normalize_cli_argv_stops_at_end_of_options_marker():
    _, subparsers = cli._build_parser()
    argv = ["qr", "--host", "127.0.0.1", "--", "--token", f"-{STRONG_GATEWAY_TOKEN}"]
    assert cli._normalize_cli_argv(argv, subparsers) == argv


@pytest.mark.parametrize("option", ["--host", "--ho"])
def test_normalize_cli_argv_does_not_consume_end_of_options_marker_as_option_value(option):
    _, subparsers = cli._build_parser()
    argv = ["qr", option, "--", "--token", "-x"]
    assert cli._normalize_cli_argv(argv, subparsers) == argv
