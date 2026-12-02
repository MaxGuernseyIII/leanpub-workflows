# Leanpub workflows

Reusable GitHub Actions workflows for Leanpub books written using Git/GitHub mode. They operate on the calling repository; no scripts need to be copied into each book repository.

## Requirements

- A Leanpub API key with Preview and publish access, stored in the calling repository as the Actions secret LEANPUB_API_KEY.
- GitHub Actions enabled. Scheduled and forced publishing callers must grant contents: write and allow the Actions token to push to the source and publish branches.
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
    percent-complete.txt  # Required: integer from 0 through 100
    release-email.txt     # Optional: content of reader notification
~~~

If the date has no scheduled book.txt, normal publication does nothing. Otherwise it copies the manifest, validates completion percentage, captures release notes, commits changes if necessary, and atomically pushes the source branch and updates the publish branch to the same commit (force-updating the latter). It requests Leanpub publication with the supplied percentage, emails readers only if release-email.txt is present, and polls job status until Leanpub reports no active job, for up to about ten minutes. Only then does it remove the dated folder and update both branches again. As in the original workflow, an empty job status indicates no running job, not an independently verified successful edition. A failed request or polling failure retains the scheduled folder for retry. Retrying after Leanpub accepted a request can publish again or repeat an email.

Publication currently uses the documented Leanpub HTTP API, including bearer authentication, rather than unverified CLI publish flags; preview uses the CLI.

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

The next dated release is moved to today and every later dated release is moved into the previous slot. The workflow rejects an empty schedule, an overdue release, a release already scheduled for today, and attempts after 11:30 PM in the configured timezone. It commits and pushes the shifted schedule before requesting publication. A shift failure prevents publication. The forced and ordinary release paths share the same concurrency group, so they cannot run simultaneously within a book repository. GitHub's default concurrency behavior can replace a pending run with a newer one.

Remove any old workflow_run trigger that publishes when Force Release completes: the reusable force workflow now invokes publication itself. If the shift is successfully pushed but publication fails, retry the normal scheduled release for the shifted date, not Force Release.

## Inputs

| Input | Preview | Scheduled | Force | Default |
| --- | --- | --- | --- | --- |
| slug | yes | yes | yes | required |
| source-branch | no | yes | yes | caller repository default branch |
| publish-branch | no | yes | yes | publish |
| release-directory | no | yes | yes | scheduled |
| timezone | no | yes | yes | America/Los_Angeles |
| release-date | no | yes | no | today |
| force-next-release | no | yes | no | false (used internally by Force Release) |

Pass the api-key secret to every workflow. Source and publish branches must be different. The schedule directory must be a repository-relative path inside the checkout. The release workflow commits to the calling repository, not this repository.

## References

- [Leanpub CLI](https://leanpub.com/help/cli)
- [Leanpub API](https://leanpub.com/help/api)
- [Reusable GitHub Actions workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
