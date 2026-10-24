import json
import os
import tempfile
import unittest

from ontrack import protocol, settings
from ontrack.profiles import ProfileStore


class ProtocolTest(unittest.TestCase):
    def test_build(self):
        self.assertEqual(protocol.build("axis", "power"), "axis.0.power?;")
        self.assertEqual(protocol.build("axis", "power", type="=", val=5000), "axis.0.power=5000;")
        self.assertEqual(protocol.build("axis", "expo", type="=", val=-20), "axis.0.expo=-20;")
        self.assertEqual(protocol.build("tmc", "trqbq_mode", type="!"), "tmc.0.trqbq_mode!;")
        self.assertEqual(protocol.build("axis", "cmdinfo", adr=24), "axis.0.cmdinfo?24;")
        self.assertEqual(protocol.build("axis", "reduction", type="=", val=2, adr=3), "axis.0.reduction=2?3;")

    def test_parse(self):
        r = protocol.parse_frame("axis.0.power?|5000")
        self.assertEqual((r.cls, r.instance, r.cmd, r.type, r.value), ("axis", 0, "power", "?", "5000"))
        r = protocol.parse_frame("axis.0.expo=-20|OK")
        self.assertEqual((r.type, r.val, r.value), ("=", -20, "OK"))
        r = protocol.parse_frame("axis.0.cmdinfo?24|1")
        self.assertEqual(r.adr, 24)
        r = protocol.parse_frame("sys.swver?|1.17.1")
        self.assertEqual((r.instance, r.value), (0, "1.17.1"))
        self.assertFalse(protocol.parse_frame("axis.0.foo?|NOT_FOUND").ok)

    def test_reader_splits_and_joins(self):
        reader = protocol.FrameReader()
        self.assertEqual(reader.feed("lixo[axis.0.power?|50"), [])
        out = reader.feed("00]\n[fx.0.spring?|64]\n[tmc.0.acttrq?|12:-3]")
        self.assertEqual([r.value for r in out], ["5000", "64", "12:-3"])
        out = reader.feed("[main.0.lsbtn?|a:1\nb:2]")
        self.assertEqual(out[0].value, "a:1\nb:2")

    def test_parse_list(self):
        self.assertEqual(protocol.parse_list("OFF=0,Lowpass=1,Notch=2"), [("OFF", 0), ("Lowpass", 1), ("Notch", 2)])


class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = ProfileStore(os.path.join(self.dir, "p.json"))

    def test_put_rename_delete_persist(self):
        self.store.put("iRacing", {"axis.0.power": 12000, "axis.0.degrees": 900, "nao.existe": 1})
        self.assertEqual(self.store.get("iRacing").values, {"axis.0.power": 12000, "axis.0.degrees": 900})
        self.assertTrue(self.store.rename("iRacing", "iRacing GT3"))
        self.store.set_active("iRacing GT3")
        again = ProfileStore(self.store.path)
        self.assertEqual(again.active, "iRacing GT3")
        self.assertEqual(again.get("iRacing GT3").values["axis.0.power"], 12000)
        again.delete("iRacing GT3")
        self.assertIsNone(again.active)
        self.assertEqual(ProfileStore(self.store.path).profiles, [])

    def test_import_official(self):
        official = {"release": 2, "global": {}, "profiles": [
            {"name": "None", "data": []},
            {"name": "ACC", "data": [
                {"fullname": "Axis", "cls": "axis", "instance": 0, "cmd": "power", "value": "20000"},
                {"fullname": "Effects", "cls": "fx", "instance": 0, "cmd": "spring", "value": "100"},
                {"fullname": "FFB Wheel", "cls": "main", "instance": 0, "cmd": "hidsendspd", "value": "2"},
            ]},
        ]}
        path = os.path.join(self.dir, "profiles.json")
        with open(path, "w") as f:
            json.dump(official, f)
        self.assertEqual(self.store.import_file(path), ["ACC"])
        self.assertEqual(self.store.get("ACC").values, {"axis.0.power": 20000, "fx.0.spring": 100})
        self.assertEqual(self.store.import_file(path), ["ACC (2)"])

    def test_params_are_unique(self):
        self.assertEqual(len(settings.ALL), len(settings.BY_KEY))
        for p in settings.ALL:
            if p.default is not None:
                self.assertTrue(p.min <= p.default <= p.max, p.key)


if __name__ == "__main__":
    unittest.main()
