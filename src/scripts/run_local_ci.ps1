param(
    [switch]$All
)

Write-Host "Activating venv and running local CI: lint, typecheck, tests"
& .\venv\Scripts\Activate.ps1

Write-Host "Running ruff..."
& python -m ruff check .

Write-Host "Running mypy..."
& python -m mypy -p yayay

Write-Host "Running Django tests..."
& python manage.py test

Write-Host "Local CI finished."
