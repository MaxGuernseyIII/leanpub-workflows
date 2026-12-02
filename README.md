# Leanpub workflows

Reusable GitHub Actions workflows for Leanpub books written using Git/GitHub mode. They operate on the calling repository; no scripts need to be copied into each book repository.

## Requirements

- A Leanpub API key with Preview and publish access, stored in the calling repository as the Actions secret LEANPUB_API_KEY.
- GitHub Actions enabled. Publishing callers must grant contents: write and allow the Actions token to push to the publish branch. Scheduled and forced publication also require permission to push to the source branch.
- Configure Leanpub to read the intended branches for preview and publication. The workflows assume the published manifest is manuscript/book.txt.
- The examples use @master for convenience; pin a reviewed commit or release tag for production stability.

## Automatic preview

Create .github/workflows/leanpub-preview.yaml in the book repository:

~~~yaml
name: Automatic Preview on Leanpub
on:
  push:
    branches: [master] # Change to your source branch if necessary.

jobs:
  preview:
    uses: MaxGuernseyIII/leanpub-workflows/.github/workflows/leanpub-preview.yaml@master
    with:
      slug: your-book-slug
    secrets:
      api-key: ${{ secrets.LEANPUB_API_KEY }}
~~~

A newer push on the same ref cancels the preceding preview run; a run waits 180 seconds before requesting a preview. It installs the official Leanpub CLI for the x86-64 Ubuntu runner, verifies the download checksum, and submits the preview without waiting for generation to finish.

## Direct publication (including maintenance updates)

Create .github/workflows/leanpub-publish.yaml in the book repository:

~~~yaml
name: Publish Book
on:
  workflow_dispatch:
    inputs:
      percent_complete:
        description: Optional completion percentage (0 through 100)
        type: string
        default: ''
      release_notes:
        description: Optional notification to readers
        type: string
        default: ''

permissions:
  contents: write

jobs:
  publish:
    uses: MaxGuernseyIII/leanpub-workflows/.github/workflows/leanpub-publish.yml@master
    with:
      slug: your-book-slug
      percent-complete: ${{ inputs.percent_complete }}
      release-notes: ${{ inputs.release_notes }}
    secrets:
      api-key: ${{ secrets.LEANPUB_API_KEY }}
~~~

The workflow synchronizes the publish branch to the current source branch (force-updating the publish branch), requests publication, and waits for Leanpub to finish processing. It never changes the source branch and does not read or require a schedule directory.

Both publication metadata inputs are optional and independent:

- Blank or omitted percent-complete: omit publish[percent_complete] from the request. The string "0" is a valid explicit percentage.
- Blank or omitted release-notes: omit both publish[email_readers] and publish[release_notes]. Nonempty notes send the notification flag and the supplied text.
- Omitting both submits an empty form body for a maintenance publication.

Publication uses the Leanpub HTTP API with bearer authentication; preview uses the CLI. The workflow polls job status for up to about ten minutes. As before, an empty job status indicates no running job, not an independently verified successful edition.

## Scheduled publication

Create .github/workflows/leanpub-release.yaml in the book repository:

~~~yaml
name: Publish Scheduled Book
on:
  workflow_dispatch:
    inputs:
      release_date:
        description: Release date (YYYY.MM.DD); blank uses today
        type: string
        default: ''

permissions:
  contents: write

jobs:
  publish:
    uses: MaxGuernseyIII/leanpub-workflows/.github/workflows/leanpub-release.yml@master
    with:
      slug: your-book-slug
      release-date: ${{ inputs.release_date }}
    secrets:
      api-key: ${{ secrets.LEANPUB_API_KEY }}
~~~

Add your desired schedule or external dispatch mechanism to this caller. An omitted or empty release date uses today's date in the configured timezone.

Each release is stored as follows:

~~~
scheduled/
  YYYY.MM.DD/
    book.txt              # Required: complete manifest for publication
    percent-complete.txt  # Optional: integer from 0 through 100
    release-email.txt     # Optional: content of reader notification
~~~

If the date has no scheduled book.txt, scheduled publication does nothing. Otherwise it copies the manifest, validates any completion percentage, captures optional release notes, and commits the manifest to the source branch if necessary. It then invokes the same direct publication workflow described above with the prepared metadata. Missing or blank metadata files omit the corresponding API fields.

After publication succeeds, the scheduled workflow removes the dated folder and atomically updates the source and publish branches. A failed request or polling failure retains the scheduled folder for retry. Retrying after Leanpub accepted a request can publish again or repeat an email. Concurrent source changes are rejected rather than overwritten; resolve the conflict before retrying.

## Force next scheduled release

Create .github/workflows/force-next-scheduled-release.yaml:

~~~yaml
name: Force Release
on:
  workflow_dispatch:

permissions:
  contents: write

jobs:
  force:
    uses: MaxGuernseyIII/leanpub-workflows/.github/workflows/force-next-scheduled-release.yaml@master
    with:
      slug: your-book-slug
    secrets:
      api-key: ${{ secrets.LEANPUB_API_KEY }}
~~~

The next dated release is moved to today and every later dated release is moved into the previous slot. The workflow rejects an empty schedule, an overdue release, a release already scheduled for today, and attempts after 11:30 PM in the configured timezone. It commits and pushes the shifted schedule before requesting publication. A shift failure prevents publication. Direct, scheduled, and forced publication share the same concurrency group, so they cannot run simultaneously within a book repository. Scheduled publication holds that lock across preparation, publication, and consumption. GitHub's default concurrency behavior can replace a pending run with a newer one.

Remove any old workflow_run trigger that publishes when Force Release completes: the reusable force workflow now invokes publication itself. If the shift is successfully pushed but publication fails, retry the normal scheduled release for the shifted date, not Force Release.

## Inputs

| Input | Preview | Publish | Scheduled | Force | Default |
| --- | --- | --- | --- | --- | --- |
| slug | yes | yes | yes | yes | required |
| source-branch | no | yes | yes | yes | caller repository default branch |
| publish-branch | no | yes | yes | yes | publish |
| percent-complete | no | yes | from file | from file | omitted |
| release-notes | no | yes | from file | from file | omitted |
| release-directory | no | no | yes | yes | scheduled |
| timezone | no | no | yes | yes | America/Los_Angeles |
| release-date | no | no | yes | no | today |
| force-next-release | no | no | yes | no | false (used by Force Release) |

The publish workflow also exposes internal orchestration inputs expected-source-sha and lock-held. Do not set these for standalone publication. Scheduled publication uses them to verify its prepared commit and avoid reacquiring the concurrency lock it already holds.

Pass the api-key secret to every workflow. Source and publish branches must be different. The schedule directory must be a repository-relative path inside the checkout. The release workflow commits to the calling repository, not this repository.

## Versioned releases

This repository uses stable semantic versions:

| Reference | Meaning |
| --- | --- |
| @master | Current development version |
| @v1 | Highest published stable 1.x.y release |
| @v1.0 | Highest published stable 1.0.y release |
| @v1.0.9 | Immutable patch release |

### One-time setup (repository owner)

1. In Settings > General, enable immutable releases. Only full vMAJOR.MINOR.PATCH versions should be GitHub Releases. The major and minor tags must remain ordinary, movable Git tags.
2. Keep the existing Only Admins Can Tag ruleset active. The default GitHub Actions token cannot bypass it merely by having contents: write. Use a release credential belonging to an authorized bypass actor.
3. Create a fine-grained personal access token belonging to the repository administrator, limited to this repository. Grant Contents: read and write, Administration: read (to verify immutable releases), and Workflows: read and write (to permit tagging commits containing workflow changes). Alternatively use a suitably scoped GitHub App installation token supplied by a secure token-minting step and explicitly authorize the app in the tag ruleset.
4. In Settings > Environments, create an environment named release. Under deployment branches and tags, allow only the master branch (not tags or other branches). Add the token as an environment secret named RELEASE_TOKEN. Do not store this privileged credential as an ordinary repository secret. Optionally require owner approval on deployments; disable self-review prevention if the owner must both dispatch and approve.

The workflow only attempts publication for a manual dispatch from master. The protected environment prevents other branches from accessing the release credential. The normal workflow token is read-only. Rotate the release credential as needed.

### Creating a release

In Actions, select Create Release, then Run workflow on master. Enter the full version, such as v1.0.9. Leave repair_aliases unchecked.

The workflow creates an immutable GitHub Release at the exact commit selected at dispatch, generates release notes, then updates the major and minor tags in a single atomic push. Existing fixed tags are rejected, never moved. Drafts and prereleases do not participate in alias selection. Versions are compared numerically: releasing v1.0.10 after v1.1.0 updates v1.0 but leaves v1 at v1.1.0. The highest stable semantic version also determines whether the new release receives GitHub's Latest label.

If the fixed release is created but the alias push fails, resolve the underlying error and run Create Release again with the same version and repair_aliases checked. Repair mode does not create or change a fixed release; it reconciles that major and minor family to their highest immutable published releases. Release operations are serialized, and the alias push rejects intervening changes to the two tags.

Use @v1 in downstream workflows for automatic compatible updates, @v1.0 for minor-line fixes, or an immutable full version for reproducible runs. Existing @master callers remain unchanged.

See [GitHub's immutable release and tag guidance](https://docs.github.com/en/actions/how-tos/create-and-publish-actions/using-immutable-releases-and-tags-to-manage-your-actions-releases).

## References

- [Leanpub CLI](https://leanpub.com/help/cli)
- [Leanpub API](https://leanpub.com/help/api)
- [Reusable GitHub Actions workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
