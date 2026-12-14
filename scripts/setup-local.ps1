$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$environmentPath = Join-Path $projectRoot '.env'

if (Test-Path -LiteralPath $environmentPath) {
    Write-Host 'Local .env already exists; it was left unchanged.'
    exit 0
}

$keyBytes = [byte[]]::new(32)
$passwordBytes = [byte[]]::new(32)
$generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $generator.GetBytes($keyBytes)
    $generator.GetBytes($passwordBytes)
} finally {
    $generator.Dispose()
}

$applicationKey = [Convert]::ToBase64String($keyBytes)
$databasePassword = [Convert]::ToBase64String($passwordBytes)
$content = "APP_KEY=base64:$applicationKey`nPOSTGRES_PASSWORD=$databasePassword`n"
[System.IO.File]::WriteAllText($environmentPath, $content)
Write-Host 'Created local .env. No database was started or accessed.'
