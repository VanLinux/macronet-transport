param(
    [Parameter(Mandatory=$true)][string]$Installer,
    [Parameter(Mandatory=$true)][string]$ExpectedVersion,
    [string]$PreviousInstaller = '',
    [string]$PreviousVersion = '',
    [switch]$DefaultPath
)
$ErrorActionPreference = 'Stop'
$Installer = (Resolve-Path $Installer).Path
$testRoot = Join-Path $env:RUNNER_TEMP 'Prueba Héctor México'
$installDir = Join-Path $testRoot 'MacroNet Transport'
if ($DefaultPath) { $installDir = Join-Path $env:LOCALAPPDATA 'Programs\MacroNet Transport' }
$reportDir = Join-Path $env:GITHUB_WORKSPACE 'installation-results'
New-Item -ItemType Directory -Force -Path $reportDir | Out-Null
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{E867E23E-D3AD-4BE1-B249-ABF8243EAC60}_is1'
$exe = Join-Path $installDir 'MacroNet.exe'
$shortcut = Join-Path ([Environment]::GetFolderPath('Desktop')) 'MacroNet Transport.lnk'
$menuShortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'MacroNet Transport\MacroNet Transport.lnk'
$icon = Join-Path $installDir 'MacroNet.ico'

function Invoke-Setup($Setup, $Log, $Directory = '', [switch]$ExpectFailure) {
    $arguments = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=`"$Log`"")
    if ($Directory) { $arguments += "/DIR=`"$Directory`"" }
    $process = Start-Process $Setup -ArgumentList $arguments -PassThru
    if (-not $process.WaitForExit(300000)) {
        $process.Kill()
        throw 'El instalador excedió cinco minutos'
    }
    if ($ExpectFailure) {
        if ($process.ExitCode -eq 0) { throw 'Se permitió una instalación que debía rechazarse' }
    } elseif ($process.ExitCode -ne 0) {
        throw "Instalación fallida: $($process.ExitCode)"
    }
}

function Assert-Version($Version) {
    if (-not (Test-Path $exe)) { throw 'No se instaló MacroNet.exe' }
    if ((Get-Item $exe).VersionInfo.ProductVersion -ne $Version) {
        throw "El ejecutable no corresponde a MacroNet $Version"
    }
    $entry = Get-ItemProperty $reg
    if ($entry.DisplayVersion -ne $Version -or $entry.InstallLocation.TrimEnd('\') -ne $installDir) {
        throw 'El registro de Windows no corresponde a la versión o ruta instalada'
    }
    $entries = @(Get-ChildItem (Split-Path $reg) | ForEach-Object {
        Get-ItemProperty $_.PSPath
    } | Where-Object { $_.DisplayName -like 'MacroNet Transport*' })
    if ($entries.Count -ne 1) { throw 'Hay instalaciones duplicadas' }
}

function Invoke-SelfTest($ReportFolder, $Version, $OldProject = '') {
    New-Item -ItemType Directory -Force -Path $ReportFolder | Out-Null
    $report = Join-Path $ReportFolder 'comprobacion.json'
    $arguments = @('--self-test', "`"$report`"")
    if ($OldProject) { $arguments += "`"$OldProject`"" }
    $process = Start-Process $exe -ArgumentList $arguments -PassThru
    if (-not $process.WaitForExit(180000)) {
        $process.Kill()
        throw 'La prueba del ejecutable excedió tres minutos'
    }
    if (-not (Test-Path $report)) { throw "El ejecutable no produjo diagnóstico ($($process.ExitCode))" }
    $result = Get-Content $report -Raw | ConvertFrom-Json
    Write-Host (Get-Content $report -Raw)
    if (-not $result.ok) { throw $result.error }
    if ($result.version -ne $Version -or $process.ExitCode -ne 0) {
        throw 'La comprobación no corresponde a la versión instalada'
    }
    if ($result.sumo_statistics.arrived -ne 19) { throw 'SUMO no completó 19 viajes' }
    if ($OldProject -and $result.checks -notcontains 'previous_mnet_open') {
        throw 'No se abrió el ejercicio histórico'
    }
    if ($Version -eq $ExpectedVersion) {
        foreach ($check in @('summary_and_self_contained_report', 'fares', 'mnet_roundtrip',
                             'statsmodels_calibration', 'four_stages_and_qt', 'wardrop')) {
            if ($result.checks -notcontains $check) { throw "Falta comprobación: $check" }
        }
    }
}

# Sin acceso a los Python/SUMO que pudiera tener la imagen de GitHub.
$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
$env:SUMO_HOME = Join-Path $testRoot 'SUMO externo inexistente'
$env:PYTHONHOME = Join-Path $testRoot 'Python externo inexistente'
$env:PYTHONPATH = ''
Remove-Item Env:QT_PLUGIN_PATH -ErrorAction SilentlyContinue
Remove-Item Env:QT_QPA_PLATFORM_PLUGIN_PATH -ErrorAction SilentlyContinue
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
$env:HTTP_PROXY = 'http://127.0.0.1:9'
$env:HTTPS_PROXY = 'http://127.0.0.1:9'

$oldProject = ''
$preserved = @{}
if ($PreviousInstaller) {
    $PreviousInstaller = (Resolve-Path $PreviousInstaller).Path
    $directory = if ($DefaultPath) { '' } else { $installDir }
    Invoke-Setup $PreviousInstaller (Join-Path $reportDir 'anterior.log') $directory
    Assert-Version $PreviousVersion
    $oldFolder = Join-Path $reportDir 'trabajos-anteriores'
    Invoke-SelfTest $oldFolder $PreviousVersion
    $oldProject = Join-Path $oldFolder 'Práctica México.mnet'
    Get-ChildItem $oldFolder -File -Recurse | ForEach-Object {
        $preserved[$_.FullName] = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
    }
    # Un archivo no administrado incluso dentro de la instalación se conserva.
    $personal = Join-Path $installDir 'mis-matrices.csv'
    Set-Content $personal 'zona,viajes'
    $preserved[$personal] = (Get-FileHash $personal).Hash
    $settings = 'HKCU:\Software\MacroNet Transport\MacroNet Transport\appearance'
    New-Item -Path $settings -Force | Out-Null
    Set-ItemProperty $settings -Name mode -Value dark
    $env:MACRONET_EXPECTED_THEME = 'dark'

    # Se usa un ejecutable histórico en funcionamiento: el instalador no debe cerrarlo.
    if ($PreviousVersion -eq '3.4.0') {
        $running = Start-Process $exe -PassThru
        try {
            for ($i = 0; $i -lt 60 -and $running.MainWindowHandle -eq 0; $i++) {
                Start-Sleep -Milliseconds 500
                $running.Refresh()
            }
            if ($running.MainWindowHandle -eq 0) { throw 'No abrió MacroNet anterior' }
            Invoke-Setup $Installer (Join-Path $reportDir 'aplicacion-abierta.log') -ExpectFailure
            $running.Refresh()
            if ($running.HasExited) { throw 'El instalador cerró MacroNet sin permiso' }
            Assert-Version $PreviousVersion
            $null = $running.CloseMainWindow()
            if (-not $running.WaitForExit(30000)) { throw 'MacroNet no cerró normalmente' }
        } finally {
            if (-not $running.HasExited) { $running.Kill() }
        }
    }

    # Sin /DIR: necesariamente debe reconocer también rutas personalizadas.
    Invoke-Setup $Installer (Join-Path $reportDir 'actualizacion.log')
} else {
    $directory = if ($DefaultPath) { '' } else { $installDir }
    Invoke-Setup $Installer (Join-Path $reportDir 'instalacion.log') $directory
}
Assert-Version $ExpectedVersion

if (-not (Test-Path $icon -PathType Leaf)) { throw 'No se instaló el icono de MacroNet' }
$shell = New-Object -ComObject WScript.Shell
foreach ($link in @($shortcut, $menuShortcut)) {
    if (-not (Test-Path $link)) { throw "Falta el acceso directo $link" }
    $entry = $shell.CreateShortcut($link)
    $iconPath = $entry.IconLocation.Split(',')[0].Trim().Trim('"')
    if ($entry.TargetPath -ne $exe -or $iconPath -ne $icon) {
        throw "El acceso directo no apunta al ejecutable y al icono de MacroNet: $link"
    }
}
$links = @(Get-ChildItem ([Environment]::GetFolderPath('Desktop')), ([Environment]::GetFolderPath('Programs')) -Recurse -Filter '*MacroNet*.lnk')
if ($links.Count -ne 3) { throw 'Faltan accesos directos o están duplicados' }

Invoke-SelfTest $reportDir $ExpectedVersion $oldProject
foreach ($file in $preserved.Keys) {
    if (-not (Test-Path $file) -or (Get-FileHash $file).Hash -ne $preserved[$file]) {
        throw "Se modificó o eliminó un archivo del usuario: $file"
    }
}

if (-not $PreviousInstaller) {
    # Simula una versión futura registrada. El instalador real debe negarse a
    # reemplazarla; los instaladores históricos no pueden adquirir esta protección.
    Set-ItemProperty $reg -Name DisplayVersion -Value '99.0.0'
    try {
        Invoke-Setup $Installer (Join-Path $reportDir 'rechazo-retroceso.log') -ExpectFailure
        if ((Get-ItemProperty $reg).DisplayVersion -ne '99.0.0') { throw 'Se permitió el retroceso' }
    } finally {
        Set-ItemProperty $reg -Name DisplayVersion -Value $ExpectedVersion
    }
    Assert-Version $ExpectedVersion

    # Inventario de una hipotética versión anterior: únicamente el componente
    # intacto puede desaparecer. El modificado y el no inventariado se conservan.
    $manifest = Join-Path $installDir 'installed-files.txt'
    $obsolete = Join-Path $installDir 'obsolete-test.dll'
    $modified = Join-Path $installDir 'modified-test.dll'
    $personal = Join-Path $installDir 'personal.mnet'
    Set-Content $obsolete 'componente antiguo'
    Set-Content $modified 'componente antiguo'
    Set-Content $personal 'ejercicio del usuario'
    $hash = (Get-FileHash $obsolete).Hash.ToLower()
    Add-Content $manifest "obsolete-test.dll|$hash" -Encoding utf8
    Add-Content $manifest "modified-test.dll|$hash" -Encoding utf8
    Set-Content $modified 'modificado por usuario'
    Invoke-Setup $Installer (Join-Path $reportDir 'reinstalacion.log')
    if (Test-Path $obsolete) { throw 'No se retiró el componente obsoleto' }
    if (-not (Test-Path $modified) -or -not (Test-Path $personal)) {
        throw 'Se eliminaron archivos no administrados o modificados'
    }
}

# El desinstalador debe conservar los trabajos fuera de la instalación.
$uninstall = Join-Path $installDir 'unins000.exe'
$process = Start-Process $uninstall -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') -Wait -PassThru
if ($process.ExitCode -ne 0) { throw 'Falló la desinstalación' }
if (Test-Path $exe) { throw 'El ejecutable sigue instalado' }
if (-not (Test-Path (Join-Path $reportDir 'Práctica México.mnet'))) { throw 'Se perdió el ejercicio del usuario' }
if ((Test-Path $shortcut) -or (Test-Path $menuShortcut) -or (Test-Path $reg)) {
    throw 'No se retiraron los accesos directos o el registro'
}
