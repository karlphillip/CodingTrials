# Exercise controller.cmd in a child shell. The stand-in prints arguments and never launches WSL.
$ErrorActionPreference = 'Stop'
$launcher = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'controller.cmd'
$work = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))

function Test-DomainArguments([string]$command, [string]$expected) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $env:ComSpec
    $info.Arguments = '/d /c ""' + $launcher + '" ' + $command + '"'
    $info.WorkingDirectory = $work.FullName
    $info.UseShellExecute = $false
    $info.RedirectStandardOutput = $true
    $info.EnvironmentVariables['PATH'] = $work.FullName + ';' + $info.EnvironmentVariables['PATH']
    $child = [Diagnostics.Process]::Start($info)
    $actual = $child.StandardOutput.ReadToEnd().Trim()
    $child.WaitForExit()
    if ($child.ExitCode -ne 0 -or $actual -cne "python3|-B|-m|controller|$expected") {
        throw "Unexpected controller arguments for $command"
    }
}

try {
    Add-Type -OutputAssembly (Join-Path $work.FullName 'wsl.exe') -OutputType ConsoleApplication -TypeDefinition @'
public class DomainControllerFixture {
    public static int Main(string[] args) {
        int i = System.Array.IndexOf(args, "--exec");
        if (i < 0) return 2;
        System.Console.WriteLine(string.Join("|", args, i + 1, args.Length - i - 1));
        return 0;
    }
}
'@
    Test-DomainArguments 'list --profile complete --domain vision --difficulty expert' 'list|--profile|complete|--domain|vision|--difficulty|expert'
    Test-DomainArguments 'status "runs/path with spaces" --tui' 'status|runs/path with spaces|--tui'
    Test-DomainArguments 'benchmark Four --model-name "Local Model" --pictures off --plan' 'benchmark|Four|--model-name|Local Model|--pictures|off|--plan'
    Test-DomainArguments 'threadcheck --profile challenge-9-pilot-r2.1 --repeats 3 --replay runs/v5/challenge-9-pilot-r2.1/ModelA-all-projects' 'threadcheck|--profile|challenge-9-pilot-r2.1|--repeats|3|--replay|runs/v5/challenge-9-pilot-r2.1/ModelA-all-projects'
    Test-DomainArguments 'run Full-A --plan' 'run|Full-A|--plan'
    Test-DomainArguments 'run Focus-A --domain vision --plan' 'run|Focus-A|--domain|vision|--plan'
    Test-DomainArguments 'run Study --profile challenge-2 --domain graphics --project CG-032 --budget 16384 --plan' 'run|Study|--profile|challenge-2|--domain|graphics|--project|CG-032|--budget|16384|--plan'
    Test-DomainArguments 'run Trial --profile challenge-3 --telemetry --plan' 'run|Trial|--profile|challenge-3|--telemetry|--plan'
    Test-DomainArguments 'list --domain C++' 'list|--domain|C++'
    Test-DomainArguments 'list --domain "3D graphics"' 'list|--domain|3D graphics'
    Test-DomainArguments 'run Pilot --profile challenge --domain cpp --smoke --plan' 'run|Pilot|--profile|challenge|--domain|cpp|--smoke|--plan'
} finally {
    Remove-Item -LiteralPath $work.FullName -Recurse -Force
}
