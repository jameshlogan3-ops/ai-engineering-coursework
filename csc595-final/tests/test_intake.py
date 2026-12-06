import pytest
from intake import IntakeRefused, load_file


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_password_column_refused(tmp_path):
    p = write(tmp_path, "bad.csv", "record_id,password\nA,secret1\n")
    with pytest.raises(IntakeRefused):
        load_file(p)


def test_clean_file_accepted(tmp_path):
    p = write(tmp_path, "ok.csv", "record_id,owner\nA,bob\n")
    rows, _ = load_file(p)
    assert rows[0]["record_id"] == "A"


def test_same_file_same_hash(tmp_path):
    p = write(tmp_path, "ok.csv", "record_id,owner\nA,bob\n")
    assert load_file(p)[1] == load_file(p)[1]


def test_empty_and_wrong_type_refused(tmp_path):
    with pytest.raises(IntakeRefused):
        load_file(write(tmp_path, "empty.csv", "record_id,owner\n"))
    with pytest.raises(IntakeRefused):
        load_file(write(tmp_path, "x.txt", "hello"))


def test_bom_csv_still_reads(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_bytes("﻿record_id,owner\nA,bob\n".encode("utf-8"))
    rows, _ = load_file(p)
    assert "record_id" in rows[0]
