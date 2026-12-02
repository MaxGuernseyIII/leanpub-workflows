# Leanpub workflows

Reusable GitHub Actions workflows for Leanpub books written using Git/GitHub mode. They operate on the calling repository; no scripts need to be copied into each book repository.

## Requirements

- A Leanpub API key with Preview and publish access, stored in the calling repository as the Actions secret LEANPUB_API_KEY.
- GitHub Actions enabled. Publishing callers must grant contents: write and allow the Actions token to push to the publish branch. Scheduled and forced publication also require permission to push to the source branch.
- Configure Leanpub to read the intended branches for preview and publication. The workflows assume the published manifest is manuscript/book.txt.
- The examples use `@v1` to receive compatible releases automatically. Pin a full release version or commit SHA for reproducible runs.

## Automatic preview

Create .github/workflows/leanpub-preview.yaml in the book repository:

~~~yaml
name: Automatic Preview on Leanpub
on:
  push:
    branches: [master] # Change to your source branch if necessary.

jobs:
  preview:
    uses: MaxGuernseyIII/leanpub-workflows/.github/workflows/leanpub-preview.yaml@v1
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
    uses: MaxGuernseyIII/leanpub-workflows/.github/workflows/leanpub-publish.yml@v1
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
    uses: MaxGuernseyIII/leanpub-workflows/.github/workflows/leanpub-release.yml@v1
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
    uses: MaxGuernseyIII/leanpub-workflows/.github/workflows/force-next-scheduled-release.yaml@v1
    with:
      slug: your-book-slug
    secrets:
      api-key: ${{ secrets.LEANPUB_API_KEY }}
~~~

The next dated release is moved to today and every later dated release is moved into the previous slot. The workflow rejects an empty schedule, an overdue release, a release already scheduled for today, and attempts after 11:30 PM in the configured timezone. It commits and pushes the shifted schedule before requesting publication. A shift failure prevents publication. Direct, scheduled, and forced publication share the same concurrency group, so they cannot run simultaneously within a book repository. Scheduled publication holds that lock across preparation, publication, and consumption. GitHub's default concurrency behavior can replace a pending run with a newer one.

If the shift is successfully pushed but publication fails, retry the normal scheduled release for the shifted date, not Force Release.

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

## Versions

Use `@v1` for automatic updates within major version 1, `@v1.0` to stay on the 1.0 release line, or a full version such as `@v1.0.9` to pin an immutable release.

## References

- [Leanpub CLI](https://leanpub.com/help/cli)
- [Leanpub API](https://leanpub.com/help/api)
- [Reusable GitHub Actions workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
