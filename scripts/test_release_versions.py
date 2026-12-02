import unittest
from unittest.mock import patch

from release_versions import alias_targets, plan_release, version_key, wait_for_release


def release(tag, *, draft=False, prerelease=False, immutable=True):
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": prerelease,
        "immutable": immutable,
    }


def refs_for(*tags):
    return {f"refs/tags/{tag}": "a" * 40 for tag in tags}


class ReleaseVersionsTests(unittest.TestCase):
    def test_canonical_stable_versions_only(self):
        self.assertEqual(version_key("v1.10.9"), (1, 10, 9))
        self.assertEqual(version_key("v0.0.0"), (0, 0, 0))
        for tag in ("1.2.3", "v1.2", "v1.02.3", "v1.2.3-rc.1", "v1.2.3+build"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                version_key(tag)

    def test_numeric_order(self):
        self.assertEqual(
            alias_targets("v1.0.10", ["v1.0.9", "v1.0.10", "v1.1.0"]),
            {"v1": "v1.1.0", "v1.0": "v1.0.10"},
        )
        self.assertEqual(
            alias_targets("v1.10.0", ["v1.9.99", "v1.10.0", "v2.0.0"]),
            {"v1": "v1.10.0", "v1.10": "v1.10.0"},
        )

    def test_backport_does_not_move_major_backward(self):
        tags = ("v1.0.1", "v1.1.0", "v2.0.0")
        aliases, latest = plan_release(
            "v1.0.2", [release(tag) for tag in tags], refs_for(*tags), False
        )
        self.assertEqual(aliases, {"v1": "v1.1.0", "v1.0": "v1.0.2"})
        self.assertFalse(latest)

    def test_first_release(self):
        self.assertEqual(
            plan_release("v1.0.0", [], {}, False),
            ({"v1": "v1.0.0", "v1.0": "v1.0.0"}, True),
        )

    def test_drafts_and_prereleases_do_not_float(self):
        releases = [
            release("v1.9.0", draft=True),
            release("v1.8.0", prerelease=True),
            release("v1.0.0"),
        ]
        aliases, latest = plan_release(
            "v1.0.1", releases, refs_for("v1.0.0", "v1.8.0"), False
        )
        self.assertEqual(aliases, {"v1": "v1.0.1", "v1.0": "v1.0.1"})
        self.assertTrue(latest)

    def test_duplicate_release_and_unreleased_tag_are_rejected(self):
        with self.assertRaises(ValueError):
            plan_release("v1.0.0", [release("v1.0.0")], refs_for("v1.0.0"), False)
        with self.assertRaises(ValueError):
            plan_release("v1.0.0", [], refs_for("v1.0.0"), False)

    def test_repair_uses_latest_releases_not_requested_version(self):
        tags = ("v1.0.0", "v1.0.9", "v1.1.0")
        aliases, _ = plan_release(
            "v1.0.0", [release(tag) for tag in tags], refs_for(*tags), True
        )
        self.assertEqual(aliases, {"v1": "v1.1.0", "v1.0": "v1.0.9"})

    def test_refuse_mutable_target_or_release_backed_alias(self):
        with self.assertRaises(ValueError):
            plan_release(
                "v1.0.0", [release("v1.1.0", immutable=False)],
                refs_for("v1.1.0"), False
            )
        with self.assertRaises(ValueError):
            plan_release("v1.0.0", [release("v1")], refs_for("v1"), False)

    def test_repair_requires_existing_immutable_release(self):
        with self.assertRaises(ValueError):
            plan_release("v1.0.0", [], {}, True)
        with self.assertRaises(ValueError):
            plan_release(
                "v1.0.0", [release("v1.0.0", immutable=False)],
                refs_for("v1.0.0"), True
            )

    @patch("release_versions.time.sleep")
    @patch("release_versions.remote_tags")
    @patch("release_versions.list_releases")
    def test_wait_for_delayed_release_and_tag(self, list_releases, remote_tags, sleep):
        version = "v1.0.0"
        visible = [release(version)]
        refs = refs_for(version)
        list_releases.side_effect = [[], [release(version, immutable=False)], visible, visible]
        remote_tags.side_effect = [{}, refs, {}, refs]

        self.assertEqual(
            wait_for_release("owner/repo", version, expected_sha="a" * 40),
            (visible, refs),
        )
        self.assertEqual(list_releases.call_count, 4)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2, 4])

    @patch("release_versions.time.sleep")
    @patch("release_versions.remote_tags")
    @patch("release_versions.list_releases")
    def test_wait_fails_closed_on_timeout(self, list_releases, remote_tags, sleep):
        list_releases.return_value = []
        remote_tags.return_value = {}

        with self.assertRaisesRegex(ValueError, "No floating tags moved"):
            wait_for_release("owner/repo", "v1.0.0", attempts=3)

        self.assertEqual(list_releases.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("release_versions.time.sleep")
    @patch("release_versions.remote_tags")
    @patch("release_versions.list_releases")
    def test_wait_rejects_unexpected_fixed_tag_sha(self, list_releases, remote_tags, sleep):
        list_releases.return_value = [release("v1.0.0")]
        remote_tags.return_value = refs_for("v1.0.0")

        with self.assertRaisesRegex(ValueError, "does not identify the dispatched commit"):
            wait_for_release("owner/repo", "v1.0.0", expected_sha="b" * 40)

        sleep.assert_not_called()

    @patch("release_versions.time.sleep")
    @patch("release_versions.remote_tags")
    @patch("release_versions.list_releases")
    def test_wait_in_repair_mode_accepts_existing_release(self, list_releases, remote_tags, sleep):
        releases = [release("v1.0.0")]
        refs = refs_for("v1.0.0")
        list_releases.return_value = releases
        remote_tags.return_value = refs

        self.assertEqual(wait_for_release("owner/repo", "v1.0.0"), (releases, refs))
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
