"""Pengujian modul integrasi WebAPI BPS (parser, fallback, perakitan bundle)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src import bps_api
from src.bps_api import (
    BPSDatasetBundle,
    assemble_bundle,
    fetch_bps_bundle,
    get_api_key,
    parse_dynamic_payload,
)
from src.data_loader import load_bps_datasets_auto

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _payload_provinsi() -> dict:
    """Payload tiruan model=data: TPT total provinsi, 2 periode."""
    return {
        "status": "OK",
        "vervar": [
            {"val": "1", "label": "Jawa Barat"},
            {"val": "2", "label": "Bali"},
        ],
        "turvar": [{"val": "0", "label": "Total"}],
        "tahun": [
            {"val": "201", "label": "Februari 2026"},
            {"val": "202", "label": "Agustus 2026"},
        ],
        "datacontent": {
            "1550201": "6,50",  # Jabar Feb
            "1550202": "6,67",  # Jabar Agu
            "2550201": "3,10",  # Bali Feb
            "2550202": "3,28",  # Bali Agu
        },
    }


def _payload_kabkota() -> dict:
    """Payload tiruan model=data: TPT menurut jenis kelamin kab/kota 2025."""
    return {
        "status": "OK",
        "vervar": [
            {"val": "1", "label": "Kota Bekasi"},
            {"val": "2", "label": "Kabupaten Bekasi"},
        ],
        "turvar": [
            {"val": "20", "label": "Laki-laki"},
            {"val": "21", "label": "Perempuan"},
            {"val": "22", "label": "Total"},
        ],
        "tahun": [{"val": "115", "label": "2025"}],
        "datacontent": {
            "15620115": "5,10",
            "15621115": "5,60",
            "15622115": "5,35",
            "25620115": "4,20",
            "25621115": "4,80",
            "25622115": "4,50",
        },
    }


def _config_kab() -> dict:
    return {
        "tables": [
            {
                "key": "prov",
                "role": "provinsi",
                "domain": "0000",
                "var_id": "55",
                "th": "201:202",
                "periods": {
                    "tpt_februari_2026": "Februari 2026",
                    "tpt_agustus_2026": "Agustus 2026",
                },
                "dimensi_total": "Total",
            },
            {
                "key": "kab",
                "role": "kabkota",
                "domain": "3200",
                "var_id": "56",
                "th": "115",
                "periode": "2025",
                "provinsi": "Jawa Barat",
                "dimensi": {
                    "tpt_laki_laki": "Laki-laki",
                    "tpt_perempuan": "Perempuan",
                    "tpt_total": "Total",
                },
            },
        ]
    }


def _empty_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mengosongkan st.secrets agar uji env fallback tidak membaca secrets.toml asli."""
    import streamlit as st

    class _EmptySecrets(dict):
        def get(self, key, default=None):  # noqa: D401
            return default

    monkeypatch.setattr(st, "secrets", _EmptySecrets())


def test_get_api_key_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    _empty_secrets(monkeypatch)
    monkeypatch.setenv("BPS_API_KEY", "token-rahasia-uji")
    assert get_api_key() == "token-rahasia-uji"


def test_get_api_key_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    _empty_secrets(monkeypatch)
    monkeypatch.delenv("BPS_API_KEY", raising=False)
    monkeypatch.setenv("BPS_API_KEY", "")
    assert get_api_key() in (None, "")


def test_parse_dynamic_payload() -> None:
    tidy = parse_dynamic_payload(_payload_provinsi(), var_id="55")
    assert len(tidy) == 4
    assert set(tidy["wilayah"]) == {"Jawa Barat", "Bali"}
    jabar_agu = tidy[(tidy["wilayah"] == "Jawa Barat") & (tidy["periode"] == "Agustus 2026")]
    assert float(jabar_agu["nilai"].iloc[0]) == pytest.approx(6.67)


def test_parse_dynamic_payload_gender() -> None:
    tidy = parse_dynamic_payload(_payload_kabkota(), var_id="56")
    assert len(tidy) == 6
    bekasi_kota = tidy[(tidy["wilayah"] == "Kota Bekasi") & (tidy["dimensi"] == "Perempuan")]
    assert float(bekasi_kota["nilai"].iloc[0]) == pytest.approx(5.60)


def test_fetch_bps_bundle_without_key_returns_none(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _empty_secrets(monkeypatch)
    monkeypatch.delenv("BPS_API_KEY", raising=False)
    monkeypatch.setenv("BPS_API_KEY", "")
    assert fetch_bps_bundle(tmp_path) is None


def test_fetch_bps_bundle_without_config_returns_none(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BPS_API_KEY", "dummy-token")
    # Tanpa data/bps_api_config.json -> fallback sebelum ada request HTTP.
    assert fetch_bps_bundle(tmp_path) is None


def test_fetch_bps_bundle_template_config_returns_none(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BPS_API_KEY", "dummy-token")
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    placeholder = {
        "tables": [
            {"key": "provinsi", "role": "provinsi", "domain": "0000", "var_id": "<ID_VAR>", "th": "<TH>"},
        ]
    }
    (data_dir / bps_api.CONFIG_FILENAME).write_text(json.dumps(placeholder), encoding="utf-8")
    assert fetch_bps_bundle(tmp_path) is None


def test_assemble_bundle_from_parsed_payloads(tmp_path: Path) -> None:
    config = _config_kab()
    frames = []
    for spec in config["tables"]:
        payload = _payload_provinsi() if spec["role"] == "provinsi" else _payload_kabkota()
        tidy = parse_dynamic_payload(payload, spec["var_id"])
        tidy["role"] = spec["role"]
        tidy["spec_key"] = spec["key"]
        frames.append(tidy)

    bundle = assemble_bundle(frames, config, snapshot_paths={})
    assert isinstance(bundle, BPSDatasetBundle)
    assert len(bundle.provinsi_2026) == 2
    assert bundle.provinsi_2026.loc[bundle.provinsi_2026["provinsi"] == "JAWA BARAT", "tpt_agustus_2026"].iloc[0] == pytest.approx(6.67)
    assert len(bundle.kabkota_2025) == 2
    bekasi = bundle.kabkota_2025[bundle.kabkota_2025["kabupaten_kota"] == "Kota Bekasi"].iloc[0]
    assert bekasi["tpt_total"] == pytest.approx(5.35)
    assert bekasi["provinsi"] == "JAWA BARAT"
    assert bekasi["tipe_wilayah"] == "Kota"


def test_assemble_bundle_incomplete_returns_none() -> None:
    config = _config_kab()
    tidy = parse_dynamic_payload(_payload_provinsi(), "55")
    tidy["role"] = "provinsi"
    tidy["spec_key"] = "prov"
    # Hanya provinsi, tanpa kabkota -> bundle tidak lengkap.
    assert assemble_bundle([tidy], config, snapshot_paths={}) is None


def test_load_bps_datasets_auto_falls_back_to_csv(monkeypatch: pytest.MonkeyPatch) -> None:
    _empty_secrets(monkeypatch)
    monkeypatch.delenv("BPS_API_KEY", raising=False)
    monkeypatch.setenv("BPS_API_KEY", "")
    bundle = load_bps_datasets_auto(PROJECT_ROOT)
    assert len(bundle.provinsi_2026) == 38
    assert len(bundle.kabkota_2025) == 514
    assert bundle.metadata["sumber_data"] == "CSV cadangan (data/raw)"


def test_load_bps_datasets_auto_uses_api_bundle(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bila fetch_bps_bundle menghasilkan bundle, auto loader memakainya apa adanya."""
    from src.data_loader import load_bps_datasets

    base = load_bps_datasets(PROJECT_ROOT)
    base.metadata = dict(base.metadata, sumber_data="API BPS")
    monkeypatch.setattr(bps_api, "fetch_bps_bundle", lambda base_dir: base)
    bundle = load_bps_datasets_auto(PROJECT_ROOT)
    assert bundle.metadata["sumber_data"] == "API BPS"
