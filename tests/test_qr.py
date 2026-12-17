import json
import stat
import sys
from pathlib import Path

import pytest

from r1_hermes.qr import build_pairing_payload, write_qr_png
from tests.token_fixtures import STRONG_GATEWAY_TOKEN


class FakeQrImage:
    save_calls = []

    def save(self, target, **kwargs):
        self.save_calls.append(kwargs)
        if hasattr(target, "write"):
            target.write(b"fake-qr-png")
            return
        with Path(target).open("wb") as handle:
            handle.write(b"fake-qr-png")


class FakeQrCodeModule:
    PyPNGImage = FakeQrImage

    @staticmethod
    def make(_payload, *, image_factory):
        assert image_factory is FakeQrImage
        return FakeQrImage()


@pytest.fixture(autouse=True)
def fake_qrcode(monkeypatch):
    FakeQrImage.save_calls = []
    monkeypatch.setitem(sys.modules, "qrcode", FakeQrCodeModule())
    monkeypatch.setitem(sys.modules, "qrcode.image.pure", FakeQrCodeModule())


def test_write_qr_png_creates_owner_only_file_and_new_parent(tmp_path):
    output = tmp_path / "secret-qrs" / "pairing.png"

    written = write_qr_png("dummy-payload", output)

    assert written == output
    assert output.read_bytes() == b"fake-qr-png"
    assert FakeQrImage.save_calls == [{"kind": "PNG"}]
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert stat.S_IMODE(output.parent.stat().st_mode) == 0o700


def test_write_qr_png_refuses_to_overwrite_by_default(tmp_path):
    output = tmp_path / "pairing.png"
    output.write_bytes(b"existing-secret-qr")
    output.chmod(0o600)

    with pytest.raises(FileExistsError):
        write_qr_png("dummy-payload", output)

    assert output.read_bytes() == b"existing-secret-qr"
    assert stat.S_IMODE(output.stat().st_mode) == 0o600


def test_write_qr_png_force_overwrites_with_owner_only_permissions(tmp_path):
    output = tmp_path / "pairing.png"
    output.write_bytes(b"old-secret-qr")
    output.chmod(0o644)

    write_qr_png("dummy-payload", output, overwrite=True)

    assert output.read_bytes() == b"fake-qr-png"
    assert FakeQrImage.save_calls == [{"kind": "PNG"}]
    assert stat.S_IMODE(output.stat().st_mode) == 0o600


def test_failed_overwrite_preserves_qr_and_removes_partial_png(tmp_path, monkeypatch):
    output = tmp_path / "pairing.png"
    output.write_bytes(b"previous")

    def fail_save(self, target, **kwargs):
        target.write(b"partial")
        raise OSError("write interrupted")

    monkeypatch.setattr(FakeQrImage, "save", fail_save)
    with pytest.raises(OSError, match="write interrupted"):
        write_qr_png("dummy-payload", output, overwrite=True)

    assert output.read_bytes() == b"previous"
    assert list(tmp_path.iterdir()) == [output]


@pytest.mark.parametrize("port", [0, -1, 65536, True, False])
def test_build_pairing_payload_rejects_invalid_ports(port):
    with pytest.raises(ValueError, match="port must be an integer between 1 and 65535"):
        build_pairing_payload(hosts=["127.0.0.1"], port=port, token=STRONG_GATEWAY_TOKEN)


@pytest.mark.parametrize("port", [1, 18789, 65535])
def test_build_pairing_payload_accepts_valid_port_bounds(port):
    payload = json.loads(
        build_pairing_payload(hosts=["127.0.0.1"], port=port, token=STRONG_GATEWAY_TOKEN)
    )
    assert payload["port"] == port
