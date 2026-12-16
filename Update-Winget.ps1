param(
	[switch] $DisableZig = $false,
	[switch] $DisableCAD = $false,
	[switch] $Intel = $false,
    [switch] $Nvidia = $false,
    [switch] $Dry = $false
)

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$logFile = Join-Path $PSScriptRoot "update_winget_$timestamp.log"

# Redirect all streams (stdout + stderr) for the entire script
# Run the script block inside a subshell with redirection
powershell -NoProfile -ExecutionPolicy Bypass -File "$PSCommandPath" *> $logFile

# Add the directory of this module to PSModulePath
if (-not ($env:PSModulePath -like "*$PSScriptRoot*")) {
    $env:PSModulePath += ";$PSScriptRoot"
}
. $PSScriptRoot\jacky-utils.ps1

#Install-Module -Name Microsoft.WinGet.Client
Update-Module -Name Microsoft.WinGet.Client
Import-Module Microsoft.WinGet.Client

$GraphicApps = @("KDE.Krita","BlenderFoundation.Blender", "Inkscape.Inkscape", "Gyan.FFmpeg")
$DevApps = @("Microsoft.VisualStudio.Community", "Microsoft.PowerShell", "Git.Git", "GitHub.cli", "GitHub.GitLFS", "Kitware.CMake", "JanDeDobbeleer.OhMyPosh", "Microsoft.VisualStudioCode")
$DevAppsPython=@("astral-sh.ruff", "astral-sh.uv", "astral-sh.ty" )
$DevAppsZig=@("zig.zig", "zigtools.zls")
$DevAppsJS=@("OpenJS.NodeJS", "Oven-sh.Bun")
$AIApps = @("ggml.llamacpp", "Google.AntigravityCLI", "Google.AntigravityIDE", "GitHub.Copilot")
$OfficeApps=@("KeePassXCTeam.KeePassXC", "TheDocumentFoundation.LibreOffice", "7zip.7zip", "SumatraPDF.SumatraPDF")
#$UtilApps=@("RamenSoftware.Windhawk")
$NetworkApps=@("GlavSoft.TightVNC", "Tailscale.Tailscale")
$BrowserApps=@("Google.Chrome", "Zen-Team.Zen-Browser")
$CADApps=@("FreeCAD.FreeCAD", "KiCAD.KiCAD")
$MediaApps=@("OBSProject.OBSStudio",  "VideoLAN.VLC")
$IntelLicensingApps = @("Intel.OneAPI.BaseToolkit", "Intel.OneAPI.HPC.Toolkit", "Intel.OneAPI.DPCPP.Compatibility.Toolkit")
$NvidiaApps = @("Nvidia.CUDA", "Nvidia.PhysX")
$PWSHApps=@("Microsoft.PowerShell", "JanDeDobbeleer.OhMyPosh", "eza-community.eza", "ajeetdsouza.zoxide", "BurntSushi.ripgrep", "Devolutions.UniGetUI", "gerardog.gsudo", "AutoHotkey.AutoHotkey")

function Invoke-AsAdministrator {
    [CmdletBinding(DefaultParameterSetName = 'String')]
    param(
        [Parameter(Mandatory=$true, ParameterSetName='String', Position=0)]
        [string]$Command,

        [Parameter(Mandatory=$true, ParameterSetName='ScriptBlock', Position=0)]
        [scriptblock]$ScriptBlock,

        [Parameter(ParameterSetName='ScriptBlock')]
        [object[]]$MyArgs,

        [string]$LogFile = $null
    )

    if (-not $LogFile) {
        $timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $LogFile   = Join-Path $PSScriptRoot "update_winget_$timestamp.log"
    }

    switch ($PSCmdlet.ParameterSetName) {
        'String' {
            $cmd = @"
[Console]::SetWindowSize(20,2)
[Console]::BufferWidth  = 20
[Console]::BufferHeight = 2
[Console]::SetWindowSize(20,2)
`$ErrorActionPreference='Continue'
$Command 2>&1 | Tee-Object -FilePath '$LogFile' -Append
"@
            $argsList = "-NoProfile -Command `"$cmd`""
        }
        'ScriptBlock' {
            $sbText    = $ScriptBlock.ToString()
            $argString = ($MyArgs | ForEach-Object { "'$_'" }) -join ' '
            $cmd = @"
[Console]::SetWindowSize(20,2)
[Console]::BufferWidth  = 20
[Console]::BufferHeight = 2
`$ErrorActionPreference='Continue'
& { param($($MyArgs | ForEach-Object { '$' + $_ })) $sbText } $argString 2>&1 | Tee-Object -FilePath '$LogFile' -Append
"@
            $argsList = "-NoProfile -Command `"$cmd`""
        }
    }

    $process = Start-Process powershell -ArgumentList $argsList -Verb RunAs -WindowStyle Hidden -PassThru
    $process.WaitForExit()
    
    return $process.ExitCode
}

function Get-OneAPIDevices {
    <#
    .SYNOPSIS
        Enumerates oneAPI-compatible devices (CPU, GPU, etc.) on the system.

    .DESCRIPTION
        This function checks for Intel oneAPI runtimes and lists available devices.
        It uses SYCL (via libsycl.dll) if present, which is the programming model for oneAPI.

    .OUTPUTS
        A list of detected oneAPI devices with type and vendor.
    #>

    try {
        # Path to Intel oneAPI SYCL runtime DLL
        $syclDll = "C:\Program Files (x86)\Intel\oneAPI\compiler\latest\bin\libsycl.dll"

        if (-not (Test-Path $syclDll)) {
            Write-Output "Intel oneAPI SYCL runtime not found. Please install Intel oneAPI Base Toolkit."
            return
        }

        # Load SYCL interop
        $interop = Add-Type -MemberDefinition @"
using System;
using System.Runtime.InteropServices;

public class SyclInterop {
    [DllImport("libsycl.dll")]
    public static extern int syclDetectDevices();
}
"@ -Name "SyclInterop" -Namespace "OneAPI" -PassThru

        # Call detection (dummy example, actual SYCL interop requires C++/CLI bindings)
        $result = [OneAPI.SyclInterop]::syclDetectDevices()

        if ($result -eq 0) {
            Write-Output "No oneAPI devices detected."
        } else {
            Write-Output "OneAPI devices detected (CPU/GPU)."
        }
    }
    catch {
        Write-Output "Error: Unable to query oneAPI devices."
    }
}

function Test-CUDA-Installation {
    <#
    .SYNOPSIS
        Checks if NVIDIA CUDA is installed on the system.

    .DESCRIPTION
        This function verifies CUDA installation by:
        1. Checking for the CUDA environment variable.
        2. Looking for the CUDA toolkit directory.
        3. Checking if nvcc.exe (CUDA compiler) is available in PATH.

    .OUTPUTS
        Boolean (True if CUDA is installed, False otherwise)
    #>

    try {
        $cudaPath = $env:CUDA_PATH
        $nvcc = Get-Command nvcc.exe -ErrorAction SilentlyContinue

        if ($cudaPath -and (Test-Path $cudaPath)) {
            Write-Output "CUDA installation detected at $cudaPath"
            return $true
        }
        elseif ($nvcc) {
            Write-Output "CUDA compiler (nvcc.exe) detected in PATH."
            return $true
        }
        else {
            Write-Output "No CUDA installation detected."
            return $false
        }
    }
    catch {
        Write-Output "Error checking CUDA installation."
        return $false
    }
}

$allApps = $GraphicApps
$allApps += $DevApps + $DevAppsPython + $DevAppsJS
$allApps += $OfficeApps 
$allApps += $NetworkApps 
$allApps += $BrowserApps 
$allApps += $AIApps
$allApps += $MediaApps
$allApps += $PWSHApps

if (-not $DisableZig) {
	$allApps = $allApps + $DevAppsZig
}

if (-not $DisableCAD) {
	$allApps = $allApps + $CADApps
}

$openAPIDevices = Get-OneAPIDevices
if ($openAPIDevices -like "*OneAPI devices detected*") {
	$allApps = $allApps + $IntellicensingApps
} else {
    if ($Intel -eq $true) {
        Write-Host "Forced installation of Intel oneAPI Apps"
        $allApps = $allApps + $IntelLicensingApps
    }
}

if ($Nvidia -eq $true) {
    Write-Host "Forced installation of Nvidia Apps"
	$allApps = $allApps + $NvidiaApps
} else {
    Write-Host "Testing installation of Nvidia Apps"
    $nvCheck = Test-CUDA-Installation
    Write-Host "Test-CUDA-Installation $nvCheck"
	if ($nvCheck -eq $true) {
        Write-Host "Adding Nvidia Apps $NvidiaApps"
        $allApps = $allApps + $NvidiaApps
    }   
}


if (-not $Dry) {
   Write-Host "Installing the following apps: $allApps"
   foreach($app in $allApps) {
       Write-Host "Installing $app"
       Invoke-AsAdministrator -Command "winget install --disable-interactivity --scope machine $app" -LogFile $logFile
    #    Write-Host "Press 'q' to quit..."
    #     do {
    #         $key = [System.Console]::ReadKey($true)
    #     } until ($key.Key -eq 'Q')
   }
}

if (-not $Dry) {
    Write-Host "Updating configurations"
    $resolved = Resolve-Path -Path "$PSScriptRoot\jacky-profile.ps1" -ErrorAction Stop
    Add-IfMissing -File "$env:USERPROFILE\Onedrive\Documents\PowerShell\Microsoft.PowerShell_profile.ps1" -String ". $resolved"
}

