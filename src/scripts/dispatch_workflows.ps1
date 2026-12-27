<#
Dispatch CI-related workflows after GitHub Actions have been enabled for the repo.

Usage (run from repo root):
  powershell -ExecutionPolicy Bypass -File .\scripts\dispatch_workflows.ps1 [-WaitForCompletion]

Requires: `gh` CLI authenticated as a user with permission to run workflows.

This script will:
- dispatch `runner-check` (workflow file: `.github/workflows/runner-check.yml`) via `gh workflow run`
- dispatch `ci.yml` and `auto-pr-triage.yml`

If `-WaitForCompletion` is provided, the script will poll the run status until completion and print the final conclusion.
#>

param(
    [switch]$WaitForCompletion
)

function Invoke-WorkflowRun {
    param([string]$workflowFile)
    Write-Host "Dispatching $workflowFile..."
    $res = gh workflow run $workflowFile
    Write-Host $res
}

Invoke-WorkflowRun -workflowFile 'runner-check.yml'
Invoke-WorkflowRun -workflowFile 'ci.yml'
Invoke-WorkflowRun -workflowFile 'auto-pr-triage.yml'

if ($WaitForCompletion) {
    Write-Host 'Waiting for the CI run to complete (polling)...'
    # Find the most recent run for the CI workflow
    $runs = gh run list --workflow ci.yml --limit 1 --json databaseId,status,conclusion -q '.[0]'
    if (-not $runs) {
        Write-Warning 'No CI run found to poll.'; exit 0
    }
    $id = ($runs | ConvertFrom-Json).databaseId
    while ($true) {
        $status = gh run view $id --json status,conclusion -q '.status + "|" + (.conclusion // "null")'
        Write-Host "Run status: $status"
        if ($status -like '*completed*' -or $status -like '*failure*' -or $status -like '*cancelled*') { break }
        Start-Sleep -Seconds 6
    }
    gh run view $id --log
}
