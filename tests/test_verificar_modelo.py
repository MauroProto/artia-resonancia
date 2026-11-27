import hashlib
import json
import subprocess
import sys

import pytest

from rsna_service.verificar_modelo import MANIFEST, verify_checkpoint


def test_verifica_los_bytes_del_archivo(tmp_path):
    path = tmp_path / "modelo.pt"
    path.write_bytes(b"abcd")
    digest = hashlib.sha256(b"abcd").hexdigest()
    manifest = {"checkpoint_bytes": 4, "checkpoint_sha256": digest}
    assert verify_checkpoint(path, manifest) == digest
    path.write_bytes(b"abce")
    with pytest.raises(ValueError, match="SHA-256"):
        verify_checkpoint(path, manifest)


def test_cli_con_el_manifiesto_de_train004(tmp_path):
    assert json.loads(MANIFEST.read_text())["experiment"] == "train004-resnet34-amp"
    path = tmp_path / "best.pt"
    path.write_bytes(b"archivo de prueba")
    result = subprocess.run([sys.executable, "-m", "rsna_service.verificar_modelo", str(path)],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert "tamaño" in result.stderr
