import pandas as pd
import pytest

from database import db
from services import inspection_service as ins


def test_two_proportion_test_is_volume_aware():
    big = ins.two_proportion_test(4, 500, 38, 500)
    small = ins.two_proportion_test(0, 5, 2, 5)
    assert big["p_value"] < 0.001
    assert small["p_value"] > 0.05          # same-ish rate jump on tiny volume is not significant
    assert ins.two_proportion_test(0, 0, 1, 1)["p_value"] == 1.0
    assert ins.two_proportion_test(5, 100, 5, 100)["p_value"] > 0.4


def test_load_records_and_rates():
    df = ins.load_records("SUP-001", "Brake Assembly")
    crack = df[df["defect_type"] == "Surface Crack"].sort_values("inspection_date")
    assert list(crack["defective_qty"]) == [45, 32, 4, 38]
    assert crack["defect_rate"].iloc[0] == pytest.approx(0.09)
    assert ins.pooled_rate(crack.iloc[:2]) == pytest.approx(77 / 1000)


def test_before_after_comparison():
    df = ins.load_records("SUP-001", "Brake Assembly")
    crack = df[df["defect_type"] == "Surface Crack"]
    ba = ins.before_after(crack, "2026-02-01")
    assert ba["pre_records"] == 2 and ba["post_records"] == 2
    assert ba["pre_rate"] == pytest.approx(0.077) and ba["post_rate"] == pytest.approx(42 / 1000)


def test_upload_parsing_valid_and_invalid_rows():
    csv = (b"inspection_date,inspected_qty,defective_qty,supplier_id,material\n"
           b"2026-04-01,500,10,SUP-001,Brake Assembly\n"
           b"not-a-date,500,10,SUP-001,Brake Assembly\n"
           b"2026-04-02,100,150,SUP-001,Brake Assembly\n"
           b"2026-04-03,100,1,SUP-999,Brake Assembly\n"
           b"2026-04-04,abc,1,SUP-001,Brake Assembly\n")
    df, errors = ins.parse_upload(csv, "x.csv")
    assert len(df) == 1 and len(errors) == 4
    assert any("invalid inspection_date" in e for e in errors) and any("unknown supplier_id" in e for e in errors)


def test_upload_rejects_missing_columns_and_wrong_type():
    df, errors = ins.parse_upload(b"a,b\n1,2\n", "x.csv")
    assert df.empty and "Missing required column" in errors[0]
    df, errors = ins.parse_upload(b"x", "x.xlsx")
    assert df.empty and "CSV" in errors[0]


def test_upload_uses_defaults_and_skips_duplicates():
    csv = b"inspection_date,inspected_qty,defective_qty\n2026-04-01,200,3\n"
    df, errors = ins.parse_upload(csv, "d.csv", "SUP-002", "Engine Mount Bracket")
    assert not errors and len(df) == 1
    before = db.fetch_one("SELECT COUNT(*) n FROM inspection_records")["n"]
    assert ins.insert_records(df) == 1 and ins.insert_records(df) == 0
    assert db.fetch_one("SELECT COUNT(*) n FROM inspection_records")["n"] == before + 1
