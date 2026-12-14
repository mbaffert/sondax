"""Tests des candidats retirés (`retire_le`, SPEC §3.1)."""
import datetime
from retraits import est_retire, retires
from principale import est_declare

C = {"a": {"declare_le": "2026-01-01", "retire_le": "2026-12-13"},
     "b": {"declare_le": "2026-01-01"}}


def test_est_retire():
    assert not est_retire(C["a"], "2026-12-12")
    assert est_retire(C["a"], "2026-12-13")
    assert est_retire(C["a"], datetime.date(2027, 1, 1))
    assert not est_retire(C["b"], "2027-01-01")


def test_retires():
    assert retires(C, "2026-12-12") == set()
    assert retires(C, "2026-12-14") == {"a"}


def test_plus_declare_apres_retrait():
    assert est_declare(C["a"], "2026-12-01")
    assert not est_declare(C["a"], "2026-12-13")
    assert est_declare(C["b"], "2026-12-13")


if __name__ == "__main__":
    for t in (test_est_retire, test_retires, test_plus_declare_apres_retrait):
        t()
    print("test_retraits : OK")
