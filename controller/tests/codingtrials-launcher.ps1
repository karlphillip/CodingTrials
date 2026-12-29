# Run the real batch file in a child process. The stand-in only echoes variable names.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$work = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))

function Test-LauncherForwarding([hashtable]$settings, [string]$expected) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $env:ComSpec
    $info.Arguments = '/d /c ""' + (Join-Path $root 'codingtrials.cmd') + '" doctor"'
    $info.WorkingDirectory = $work.FullName
    $info.UseShellExecute = $false
    $info.RedirectStandardOutput = $true
    $vars = $info.EnvironmentVariables
    foreach ($key in @($vars.Keys)) {
        if ($key -like 'LEB_*' -or $key -in 'WSLENV', 'CODINGTRIALS_DISTRO') {
            $vars.Remove($key)
        }
    }
    $vars['PATH'] = $work.FullName + ';' + $vars['PATH']
    foreach ($key in $settings.Keys) { $vars[$key] = $settings[$key] }
    $child = [Diagnostics.Process]::Start($info)
    $actual = $child.StandardOutput.ReadToEnd().Trim()
    $child.WaitForExit()
    if ($child.ExitCode -ne 0 -or $actual -cne "forward=$expected") {
        throw 'Unexpected Windows launcher forwarding or exit status'
    }
}

try {
    Add-Type -OutputAssembly (Join-Path $work.FullName 'wsl.exe') -OutputType ConsoleApplication -TypeDefinition @'
public class ControllerFixture {
    public static void Main() {
        System.Console.WriteLine("forward=" + System.Environment.GetEnvironmentVariable("WSLENV"));
    }
}
'@
    Test-LauncherForwarding @{} ''
    Test-LauncherForwarding @{WSLENV='KEEP/u'} 'KEEP/u'
    Test-LauncherForwarding @{LEB_CONTEXT='0'} 'LEB_CONTEXT/u'
    Test-LauncherForwarding @{
        WSLENV='KEEP/u'; LEB_BASE_URL='http://127.0.0.1:8080/v1'
        LEB_API_KEY='fixture!&value'; LEB_TRANSPORT='auto'; CODINGTRIALS_DISTRO='Fixture'
    } 'KEEP/u:LEB_BASE_URL/u:LEB_API_KEY/u:LEB_TRANSPORT/u'
} finally {
    Remove-Item -LiteralPath $work.FullName -Recurse -Force
}
