"""Publish an immutable stable release and reconcile its major/minor aliases."""

import json
import os
import re
import subprocess
import sys

VERSION = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def version_key(tag):
    match = VERSION.fullmatch(tag)
    if match is None:
        raise ValueError(f"Expected vMAJOR.MINOR.PATCH, got {tag!r}")
    return tuple(int(part) for part in match.groups())


def stable_releases(releases):
    return {
        release["tag_name"]: release
        for release in releases
        if not release["draft"]
        and not release["prerelease"]
        and VERSION.fullmatch(release["tag_name"])
    }


def alias_targets(version, tags):
    """Return only the two aliases in the selected release's version family."""
    major, minor, _ = version_key(version)
    keys = {tag: version_key(tag) for tag in tags}
    major_tags = [tag for tag, key in keys.items() if key[0] == major]
    minor_tags = [tag for tag, key in keys.items() if key[:2] == (major, minor)]
    return {
        f"v{major}": max(major_tags, key=keys.__getitem__),
        f"v{major}.{minor}": max(minor_tags, key=keys.__getitem__),
    }


def plan_release(version, releases, refs, repair):
    """Validate before making changes, then return alias and latest decisions."""
    version_key(version)
    published = stable_releases(releases)
    release_names = {release["tag_name"] for release in releases}
    if repair:
        if version not in published or not published[version].get("immutable"):
            raise ValueError("Repair requires an existing immutable stable release.")
    elif version in release_names or f"refs/tags/{version}" in refs:
        raise ValueError(
            "That release or tag already exists. Fixed versions cannot be reused. "
            "Use repair_aliases only to reconcile an existing immutable release."
        )

    candidates = set(published) | {version}
    aliases = alias_targets(version, candidates)
    for alias, target in aliases.items():
        if alias in release_names:
            raise ValueError(f"{alias} has a GitHub Release; it cannot be a floating tag.")
        if target in published and not published[target].get("immutable"):
            raise ValueError(f"Refusing to point {alias} at mutable release {target}.")
        if target in published and f"refs/tags/{target}" not in refs:
            raise ValueError(f"Release tag {target} is missing.")
    return aliases, version == max(candidates, key=version_key)


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def api(*args):
    return json.loads(command("gh", "api", *args))


def list_releases(repo):
    pages = api("--paginate", "--slurp", f"repos/{repo}/releases?per_page=100")
    return [release for page in pages for release in page]


def remote_tags():
    return {
        ref: sha
        for sha, ref in (
            line.split("\t", 1)
            for line in command("git", "ls-remote", "--tags", "origin").splitlines()
            if line
        )
    }


def commit_for_tag(tag, refs):
    ref = f"refs/tags/{tag}"
    return refs.get(ref + "^{}", refs[ref])


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    version = os.environ["RELEASE_VERSION"]
    repair = os.environ.get("REPAIR_ALIASES", "false").lower() == "true"
    version_key(version)

    if os.environ["GITHUB_REF"] != "refs/heads/master":
        raise ValueError("Releases must be dispatched from master.")
    if not os.environ.get("GH_TOKEN"):
        raise ValueError("Configure RELEASE_TOKEN in the protected release environment.")

    # Requires Administration: read. Fail closed instead of creating a mutable
    # patch release if the setting is off or cannot be verified.
    if not api(f"repos/{repo}/immutable-releases").get("enabled"):
        raise ValueError("Enable immutable releases in repository settings first.")

    # Use the authenticated release actor, not the default Actions token.
    command("gh", "auth", "setup-git", "--hostname", "github.com")
    releases = list_releases(repo)
    refs = remote_tags()
    aliases, make_latest = plan_release(version, releases, refs, repair)

    if not repair:
        sha = os.environ["GITHUB_SHA"]
        if command("git", "rev-parse", "HEAD") != sha:
            raise ValueError("Checkout is not the requested master commit.")
        release = api(
            "--method", "POST", f"repos/{repo}/releases",
            "-f", f"tag_name={version}",
            "-f", f"target_commitish={sha}",
            "-f", f"name={version}",
            "-F", "generate_release_notes=true",
            "-F", "draft=false",
            "-F", "prerelease=false",
            "-f", f"make_latest={str(make_latest).lower()}",
        )
        if not release.get("immutable"):
            raise ValueError("GitHub did not confirm an immutable release. No aliases moved.")
        refs = remote_tags()
        if commit_for_tag(version, refs) != sha:
            raise ValueError("The new release tag does not identify the dispatched commit.")
        print(f"Created immutable release {version} at {sha}.")

    # Re-read published releases before moving aliases. The fixed tag is never
    # pushed, deleted, or rewritten, including on repair.
    releases = list_releases(repo)
    refs = remote_tags()
    aliases, _ = plan_release(version, releases, refs, repair=True)

    leases = []
    refspecs = []
    for alias, target in aliases.items():
        ref = f"refs/tags/{alias}"
        sha = commit_for_tag(target, refs)
        if ref in refs and commit_for_tag(alias, refs) == sha:
            print(f"{alias} already points to {target} ({sha}).")
            continue

        # Ensure the commit object is available even if the target is an older
        # release outside the checked-out branch's history.
        command("git", "fetch", "--no-tags", "origin", sha)
        if command("git", "cat-file", "-t", sha) != "commit":
            raise ValueError(f"Release tag {target} does not identify a commit.")

        # Expect the previously observed tag object, or no ref for creation.
        # A manual update after the snapshot causes the entire push to fail.
        leases.append(f"--force-with-lease={ref}:{refs.get(ref, '')}")
        refspecs.append(f"{sha}:{ref}")
        print(f"Plan: {alias} -> {target} ({sha}).")

    if refspecs:
        command("git", "push", "--atomic", *leases, "origin", *refspecs)
        print("Floating tags updated atomically.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"Release failed: {exc}", file=sys.stderr)
        sys.exit(1)
