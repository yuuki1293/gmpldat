from io import StringIO
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from gmpldat import Data, DataError, dump, dumps, load, loads


SOURCE = """
data;
# Network inputs
set V := A B 'C''s';
set E := (A,B) (B,'C''s');
set Route[A,B,1] := (A,B);
set Route[A,B,2] := ;
set Present : A B := A - + B + - ;
set Shift := (base,*,*) (tr) A B := A - + B - - ;
set Flat := A B B A;
param k := +2e0;
param cost default 0 : A B := A . 3 B 4 . ;
param rotated (tr) : A B := A . 9 B 8 . ;
param size [fixed,*] A .5 B -2.5e-1;
param : Demand : qty label :=
  A B 10 'x#y'
  B A . "A""B"
;
end;
"""

MODEL = """
set V;
set E dimen 2;
set Route{V,V,1..2} dimen 2;
set Present dimen 2;
set Shift dimen 3;
set Flat dimen 2;
set Demand dimen 2;
param k;
param cost{V,V};
param rotated{V,V};
param size{f in {'fixed'}, v in V}, default 0;
param qty{Demand}, default 0;
param label{Demand}, symbolic;
check: card(V) = 3 and card(E) = 2 and card(Route['A','B',2]) = 0;
check: ('A','B') in Present and ('base','B','A') in Shift;
check: ('A','B') in Flat and k = 2;
check: cost['A','A'] = 0 and cost['A','B'] = 3 and rotated['A','B'] = 8;
check: size['fixed','B'] = -.25 and qty['B','A'] = 0 and label['A','B'] = 'x#y';
var dummy >= 0;
minimize obj: dummy;
end;
"""


class DataTests(unittest.TestCase):
    def test_all_block_formats(self):
        data = loads(SOURCE, set_dims={"V": 1, "Flat": 2, "Demand": 2})
        self.assertEqual(data.sets["V", ()], [("A",), ("B",), ("C's",)])
        self.assertEqual(data.sets["Route", ("A", "B", 2)], [])
        self.assertEqual(data.sets["Present", ()], [("A", "B"), ("B", "A")])
        self.assertEqual(data.sets["Shift", ()], [("base", "B", "A")])
        self.assertEqual(data.sets["Demand", ()], [("A", "B"), ("B", "A")])
        self.assertEqual(data.params["k"], {(): 2})
        self.assertEqual(data.params["cost"], {("A", "B"): 3, ("B", "A"): 4})
        self.assertEqual(data.params["rotated"], {("B", "A"): 9, ("A", "B"): 8})
        self.assertEqual(data.params["size"], {("fixed", "A"): 0.5, ("fixed", "B"): -0.25})
        self.assertEqual(data.params["label"], {("A", "B"): "x#y", ("B", "A"): 'A"B'})
        self.assertEqual(data.params["qty"], {("A", "B"): 10})
        self.assertEqual(data.defaults, {"cost": 0})
        self.assertEqual(loads(dumps(data)), data)

    def test_streams_and_paths(self):
        data = Data(sets={("S", ()): [("1",), (1,), ("'",), ("tr",)]},
                    params={"p": {("A", 3): -2.5e-5}})
        stream = StringIO()
        dump(data, stream)
        stream.seek(0)
        self.assertEqual(load(stream), data)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "network.dat"
            dump(data, path)
            self.assertEqual(load(path), data)

    def test_defaults_and_slices(self):
        data = loads("""
            /* comment */ set E := (*,*) A B, B A;
            param default 9 : x, y := A . 7 B 8 .;
            param w [*,fixed,*] (tr) : A B := A . 4 B 3 .;
            param empty default 0 :=;
        """, param_dims={"x": 1})
        self.assertEqual(data.sets["E", ()], [("A", "B"), ("B", "A")])
        self.assertEqual(data.params["x"], {("B",): 8})
        self.assertEqual(data.params["y"], {("A",): 7})
        self.assertEqual(data.params["w"], {("B", "fixed", "A"): 4, ("A", "fixed", "B"): 3})
        self.assertEqual(data.defaults, {"x": 9, "y": 9, "empty": 0})

    def test_ambiguous_plain_records(self):
        with self.assertRaisesRegex(DataError, "set_dims"):
            loads("set E := A B C D;")
        with self.assertRaisesRegex(DataError, "param_dims"):
            loads("param x := A B 10;")
        self.assertEqual(
            loads("param x := A B 10;", param_dims={"x": 2}).params["x"],
            {("A", "B"): 10},
        )

    def test_reports_all_missing_dimensions(self):
        source = """
            set E := A B C D;
            set V := A B;
            param weight := A B 10;
            set R[A] := A B;
            set R[B] := (A,B);
            param : Demand : qty cost := A 2 3 B 4 5;
        """
        with self.assertRaises(DataError) as caught:
            loads(source)
        message = str(caught.exception)
        for entry in ("set_dims['E']", "set_dims['V']", "param_dims['weight']",
                      "one of set_dims['Demand'], param_dims['qty'], param_dims['cost']"):
            self.assertIn(entry, message)
        self.assertNotIn("set_dims['R']", message)
        data = loads(source, set_dims={"E": 2, "V": 1},
                     param_dims={"weight": 2, "cost": 1})
        self.assertEqual(data.sets["R", ("A",)], [("A", "B")])
        self.assertEqual(data.params["qty"], {("A",): 2, ("B",): 4})

    def test_invalid_records(self):
        for source in (
            "set E := (A,B) (C);",
            "set E := (A,B) (A,B);",
            "set E : X := A 1;",
            "param x [A] 4 [A] 5;",
            "param x [*,*] A;",
            "param x := 'unfinished;",
            "set S := (A); /* unfinished",
            "end; extra",
        ):
            with self.subTest(source=source), self.assertRaisesRegex(DataError, r"\d+:\d+:"):
                loads(source)

    @unittest.skipUnless(shutil.which("glpsol"), "glpsol is unavailable")
    def test_glpk_round_trip(self):
        rewritten = dumps(loads(SOURCE, set_dims={"V": 1, "Flat": 2, "Demand": 2}))
        for source in (SOURCE, rewritten):
            with TemporaryDirectory() as directory:
                model = Path(directory) / "model.mod"
                data = Path(directory) / "input.dat"
                model.write_text(MODEL, encoding="utf-8")
                data.write_text(source, encoding="utf-8")
                result = subprocess.run(
                    ["glpsol", "--check", "-m", str(model), "-d", str(data)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

if __name__ == "__main__":
    unittest.main()
