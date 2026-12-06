"""Feature B (part 1): inspection records, defect-rate statistics and CSV upload."""
import io
import math

import numpy as np
import pandas as pd

from database import db

REQUIRED_COLS = {"inspection_date", "inspected_qty", "defective_qty"}


def norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def two_proportion_test(d1: int, n1: int, d2: int, n2: int) -> dict:
    """One-sided pooled z-test for H1: rate2 > rate1. Returns z and p-value (approximate; fine for n >= ~50)."""
    if min(n1, n2) <= 0:
        return {"z": 0.0, "p_value": 1.0}
    p1, p2 = d1 / n1, d2 / n2
    pooled = (d1 + d2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return {"z": 0.0, "p_value": 1.0}
    z = (p2 - p1) / se
    return {"z": float(z), "p_value": float(1 - norm_cdf(z))}


def load_records(supplier_id: str | None = None, material: str | None = None) -> pd.DataFrame:
    sql = """SELECT r.*, s.name AS supplier_name FROM inspection_records r JOIN suppliers s USING (supplier_id)
             WHERE 1=1"""
    params = []
    if supplier_id:
        sql += " AND r.supplier_id=?"
        params.append(supplier_id)
    if material:
        sql += " AND r.material=?"
        params.append(material)
    df = pd.DataFrame(db.fetch_all(sql + " ORDER BY r.inspection_date, r.record_id", params))
    if df.empty:
        return df
    df["inspection_date"] = pd.to_datetime(df["inspection_date"])
    df["defect_rate"] = df["defective_qty"] / df["inspected_qty"]
    return df


def pooled_rate(df: pd.DataFrame) -> float:
    if df is None or df.empty:
        return float("nan")
    return float(df["defective_qty"].sum() / df["inspected_qty"].sum())


def before_after(df: pd.DataFrame, ca_date) -> dict:
    ca = pd.Timestamp(ca_date)
    pre, post = df[df["inspection_date"] < ca], df[df["inspection_date"] >= ca]
    pre_r, post_r = pooled_rate(pre), pooled_rate(post)
    change = (post_r - pre_r) / pre_r if pre_r and not np.isnan(pre_r) and not np.isnan(post_r) else float("nan")
    return {"pre_records": len(pre), "post_records": len(post), "pre_rate": pre_r, "post_rate": post_r,
            "relative_change": change}


# ------------------------------------------------------------------ upload

def parse_upload(data: bytes, filename: str, default_supplier_id: str | None = None,
                 default_material: str | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Parse and validate a CSV of inspection records. Returns (valid rows, error messages)."""
    errors: list[str] = []
    if not filename.lower().endswith(".csv"):
        return pd.DataFrame(), ["Only CSV files are supported for inspection uploads."]
    try:
        df = pd.read_csv(io.BytesIO(data))
    except Exception as exc:
        return pd.DataFrame(), [f"Could not parse the CSV: {exc}"]
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    missing = REQUIRED_COLS - set(df.columns)
    if missing:
        return pd.DataFrame(), [f"Missing required column(s): {', '.join(sorted(missing))}. "
                                "Required: inspection_date, inspected_qty, defective_qty "
                                "(optional: supplier_id, material, lot_number, defect_type, defect_description)."]
    suppliers = {r["supplier_id"] for r in db.fetch_all("SELECT supplier_id FROM suppliers")}
    if "supplier_id" not in df.columns:
        df["supplier_id"] = default_supplier_id
    if "material" not in df.columns:
        df["material"] = default_material
    for col in ("lot_number", "defect_type", "defect_description"):
        if col not in df.columns:
            df[col] = None
    good = []
    for i, row in df.iterrows():
        line = i + 2
        try:
            date = pd.to_datetime(row["inspection_date"])
            if pd.isna(date):
                raise ValueError
        except Exception:
            errors.append(f"Row {line}: invalid inspection_date.")
            continue
        try:
            n, d = int(row["inspected_qty"]), int(row["defective_qty"])
        except (TypeError, ValueError):
            errors.append(f"Row {line}: inspected_qty and defective_qty must be whole numbers.")
            continue
        if n <= 0 or d < 0 or d > n:
            errors.append(f"Row {line}: need inspected_qty > 0 and 0 <= defective_qty <= inspected_qty.")
            continue
        sup, mat = row["supplier_id"], row["material"]
        if pd.isna(sup) or sup not in suppliers:
            errors.append(f"Row {line}: unknown supplier_id {sup!r}.")
            continue
        if pd.isna(mat) or not str(mat).strip():
            errors.append(f"Row {line}: material is missing.")
            continue
        good.append({"supplier_id": sup, "material": str(mat).strip(), "inspection_date": date.strftime("%Y-%m-%d"),
                     "lot_number": None if pd.isna(row["lot_number"]) else str(row["lot_number"]),
                     "inspected_qty": n, "defective_qty": d,
                     "defect_type": None if pd.isna(row["defect_type"]) else str(row["defect_type"]),
                     "defect_description": None if pd.isna(row["defect_description"]) else str(row["defect_description"])})
    return pd.DataFrame(good), errors


def insert_records(df: pd.DataFrame, source: str = "upload") -> int:
    n = 0
    now = db.now_iso()
    with db.get_conn() as conn:
        for r in df.to_dict("records"):
            dup = conn.execute(
                "SELECT 1 FROM inspection_records WHERE supplier_id=? AND material=? AND inspection_date=? "
                "AND IFNULL(lot_number,'')=IFNULL(?, '') AND inspected_qty=? AND defective_qty=?",
                (r["supplier_id"], r["material"], r["inspection_date"], r.get("lot_number"), r["inspected_qty"],
                 r["defective_qty"])).fetchone()
            if dup:
                continue  # identical record already stored
            conn.execute(
                """INSERT INTO inspection_records (supplier_id, case_id, material, inspection_date, lot_number, inspected_qty,
                   defective_qty, defect_type, defect_description, source, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (r["supplier_id"], r.get("case_id") or None, r["material"], r["inspection_date"], r.get("lot_number"),
                 r["inspected_qty"], r["defective_qty"], r.get("defect_type"), r.get("defect_description"), source, now))
            n += 1
    return n
