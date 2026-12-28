"""The offline loop importer has one reviewed SDK, independent of legacy tools."""

import tomllib
import unittest
from pathlib import Path

CAPTURE = Path(__file__).resolve().parents[2] / "crates/ncp-loop-capture"
CORE = "sepahead-ncp-core"
REPOSITORY = "https://github.com/sepahead/NCP"
REVISION = "52716db0f7448b1caf7ddc1bb9ddd788d34f69a0"
VERSION = "2.0.0-rc.8"


def check_sdk(dependency: dict, packages: list[dict]) -> None:
    if dependency != {
        "package": CORE,
        "git": REPOSITORY,
        "rev": REVISION,
        "version": f"={VERSION}",
    }:
        raise ValueError("unexpected NCP capture dependency")
    sdk = [
        (row["name"], row["version"], row.get("source"))
        for row in packages
        if row["name"] == "ncp" or row["name"].startswith(("ncp-", "sepahead-ncp-"))
    ]
    source = f"git+{REPOSITORY}?rev={REVISION}#{REVISION}"
    if sdk != [(CORE, VERSION, source)]:
        raise ValueError("wrong or mixed NCP capture lock")


class LoopCaptureSdk(unittest.TestCase):
    def setUp(self) -> None:
        with (CAPTURE / "Cargo.toml").open("rb") as f:
            self.dependency = tomllib.load(f)["dependencies"]["ncp"]
        with (CAPTURE / "Cargo.lock").open("rb") as f:
            self.rows = tomllib.load(f)["package"]

    def test_one_reviewed_core(self) -> None:
        check_sdk(self.dependency, self.rows)

    def test_local_mutable_or_different_source_is_not_the_pin(self) -> None:
        for change in [{"path": "../rust"}, {"branch": "main"}, {"rev": "0" * 40}]:
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "dependency"),
            ):
                check_sdk({**self.dependency, **change}, self.rows)

    def test_wrong_or_mixed_lock(self) -> None:
        core = next(row for row in self.rows if row["name"] == CORE)
        for change in [
            {"version": "2.0.0"},
            {"source": core["source"][:-40] + "0" * 40},
        ]:
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "lock"),
            ):
                check_sdk(self.dependency, [{**core, **change}])
        for name in ["ncp-core", "ncp-local", CORE]:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "lock"):
                check_sdk(self.dependency, [*self.rows, {**core, "name": name}])


if __name__ == "__main__":
    unittest.main()
