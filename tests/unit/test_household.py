import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "launcher"))
from household import Household, PRIMARY, pin_hash


class HouseholdTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_existing_browser_directory_is_preserved_and_distinct(self):
        previous = self.root / "profile"
        previous.mkdir()
        marker = previous / "existing"
        marker.write_text("present")
        household = Household(self.root)
        first, second = household.profiles
        self.assertEqual(first.id, PRIMARY)
        self.assertEqual(household.browser_directory(first.id), previous)
        self.assertNotEqual(household.browser_directory(second.id), previous)
        self.assertEqual(marker.read_text(), "present")
        self.assertEqual(Household(self.root).profiles, household.profiles)

    def test_rename_and_disable_preserves_identity_and_storage(self):
        household = Household(self.root)
        second = household.profiles[1]
        path = household.browser_directory(second.id)
        household.save_profile("Weekend", second.id, enabled=False)
        reloaded = Household(self.root)
        self.assertEqual(reloaded.get(second.id).name, "Weekend")
        self.assertFalse(reloaded.get(second.id).enabled)
        self.assertEqual(reloaded.browser_directory(second.id), path)
        self.assertEqual(len(reloaded.profiles), 2)

    def test_name_limit_duplicate_and_last_enabled_are_checked(self):
        household = Household(self.root)
        with self.assertRaises(ValueError):
            household.save_profile("player 1")
        with self.assertRaises(ValueError):
            household.save_profile("x" * 25)
        household.save_profile("Player 2", household.profiles[1].id, enabled=False)
        with self.assertRaises(ValueError):
            household.save_profile("Player 1", PRIMARY, enabled=False)
        household.save_profile("Player 3")
        household.save_profile("Player 4")
        with self.assertRaises(ValueError):
            household.save_profile("Player 5")

    def test_pin_has_salt_and_lockout_survives_reopening(self):
        current = 100.0
        household = Household(self.root, now=lambda: current)
        self.assertFalse(household.has_pin)
        self.assertFalse(household.verify_pin("2706"))
        with self.assertRaises(ValueError):
            household.set_pin("270641")
        household.set_pin("2706")
        stored = json.loads(household.path.read_text())["pin"]
        self.assertNotEqual(stored["digest"], "2706")
        self.assertEqual(len(stored["salt"]), 32)
        for _ in range(5):
            self.assertFalse(household.verify_pin("9614"))
        household = Household(self.root, now=lambda: current)
        self.assertGreater(household.pin_retry_seconds(), 0)
        self.assertFalse(household.verify_pin("2706"))
        current += 61
        self.assertTrue(household.verify_pin("2706"))
        household.set_pin("0780")
        self.assertFalse(household.verify_pin("2706"))
        self.assertTrue(household.verify_pin("0780"))

    def test_legacy_parent_pin_can_authorize_conversion_without_losing_profiles(self):
        household = Household(self.root)
        expected = household.profiles
        legacy = json.loads(household.path.read_text())
        salt = "f" * 32
        legacy["version"] = 1
        legacy.pop("player_pins")
        legacy["pin"] = {"salt": salt, "digest": pin_hash("270641", salt),
                         "failures": 1, "blocked_until": 0}
        household.path.write_text(json.dumps(legacy))
        household = Household(self.root)
        self.assertEqual(household.profiles, expected)
        self.assertEqual(household.parent_pin_length, 6)
        self.assertTrue(household.verify_pin("270641"))
        household.set_pin("2706")
        household = Household(self.root)
        self.assertEqual(household.parent_pin_length, 4)
        self.assertTrue(household.verify_pin("2706"))

    def test_player_pin_reset_remove_and_lockout_are_independent(self):
        household = Household(self.root)
        second = household.profiles[1].id
        with self.assertRaises(ValueError):
            household.set_player_pin(PRIMARY, "1089")
        household.set_pin("6820")
        self.assertFalse(household.player_has_pin(PRIMARY))
        with self.assertRaises(ValueError):
            household.set_player_pin(PRIMARY, "111222")
        with self.assertRaises(ValueError):
            household.set_player_pin(PRIMARY, "6820")
        household.set_player_pin(PRIMARY, "1089")
        with self.assertRaises(ValueError):
            household.set_player_pin(second, "1089")
        with self.assertRaises(ValueError):
            household.set_pin("1089")
        household.set_player_pin(second, "0423")
        for _ in range(5):
            self.assertFalse(household.verify_pin("0423", PRIMARY))
        household = Household(self.root)
        self.assertGreater(household.pin_retry_seconds(PRIMARY), 0)
        self.assertFalse(household.verify_pin("1089", PRIMARY))
        self.assertTrue(household.verify_pin("0423", second))
        self.assertTrue(household.verify_pin("6820"))
        household.set_player_pin(PRIMARY, "9998")
        self.assertTrue(household.verify_pin("9998", PRIMARY))
        household.set_player_pin(PRIMARY, None)
        self.assertFalse(Household(self.root).player_has_pin(PRIMARY))

    def test_invalid_settings_are_not_silently_replaced(self):
        settings = self.root / "household.json"
        settings.write_text('{"profiles": []}')
        with self.assertRaises(ValueError):
            Household(self.root)
        self.assertEqual(settings.read_text(), '{"profiles": []}')


if __name__ == "__main__":
    unittest.main()
