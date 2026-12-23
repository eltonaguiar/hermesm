param(
  [string]$ExeName = "chrome.exe",
  [string]$ExePath = "",
  [string]$Out = "",
  [switch]$Topmost,
  [int]$WaitSeconds = 0,
  [string]$ClassPrefix = ""
)
# Enumerates top-level windows of every process named $ExeName (optionally restricted to
# $ExePath), prints pid/vis/class/title/rect/ex/style, and optionally captures the largest
# visible matching window to $Out (PrintWindow) after un-occluding it with HWND_TOPMOST.

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public class WinState {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder sb, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder sb, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern IntPtr GetWindowLongPtr(IntPtr h, int idx);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
  [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr h, uint cmd);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
}
"@

$procs = @(Get-CimInstance Win32_Process -Filter "Name='$ExeName'")
if ($ExePath -ne "") { $procs = @($procs | Where-Object { $_.ExecutablePath -ieq $ExePath }) }
$pids = @($procs | ForEach-Object { $_.ProcessId })
Write-Output ("processes: " + $procs.Count)
if ($procs.Count -eq 0) { exit 0 }
$procs | Where-Object { $_.CommandLine -notmatch '--type=' } | ForEach-Object {
  Write-Output ("MAIN pid=" + $_.ProcessId + " ppid=" + $_.ParentProcessId + " created=" + $_.CreationDate + " cmd=" + $_.CommandLine)
}

$script:rows = New-Object System.Collections.ArrayList
$script:found = [IntPtr]::Zero
$script:best = 0
[void][WinState]::EnumWindows({ param($h,$l)
  $p = 0; [void][WinState]::GetWindowThreadProcessId($h,[ref]$p)
  if ($pids -contains [int]$p) {
    $cls = New-Object Text.StringBuilder 256; [void][WinState]::GetClassName($h,$cls,256)
    $tt = New-Object Text.StringBuilder 256; [void][WinState]::GetWindowText($h,$tt,256)
    $rr = New-Object WinState+RECT; [void][WinState]::GetWindowRect($h,[ref]$rr)
    $ex = [WinState]::GetWindowLongPtr($h,-20).ToInt64()
    $st = [WinState]::GetWindowLongPtr($h,-16).ToInt64()
    $vis = [WinState]::IsWindowVisible($h)
    $own = [WinState]::GetWindow($h,4) -ne [IntPtr]::Zero
    $w = $rr.R - $rr.L; $hh = $rr.B - $rr.T
    [void]$script:rows.Add(("pid={0,6} vis={1,-5} owned={2,-5} class={3} title=[{4}] {5}x{6} ex=0x{7:X} st=0x{8:X}" -f $p,$vis,$own,$cls.ToString(),$tt.ToString(),$w,$hh,$ex,$st))
    if ($vis -and $w*$hh -gt $script:best -and ($ClassPrefix -eq "" -or $cls.ToString().StartsWith($ClassPrefix))) {
      $script:best = $w*$hh; $script:found = $h
    }
  }
  return $true }, [IntPtr]::Zero)

$script:rows | ForEach-Object { $_ }

if ($Out -eq "") { exit 0 }
if ($script:found -eq [IntPtr]::Zero) { Write-Output "NO VISIBLE MATCHING WINDOW"; exit 1 }

if ($Topmost) { [void][WinState]::SetWindowPos($script:found, [IntPtr](-1), 0,0,0,0, 0x0013) }
if ($WaitSeconds -gt 0) { Start-Sleep -Seconds $WaitSeconds }

$rr = New-Object WinState+RECT; [void][WinState]::GetWindowRect($script:found,[ref]$rr)
$w = $rr.R - $rr.L; $h2 = $rr.B - $rr.T
$bmp = New-Object System.Drawing.Bitmap $w, $h2
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()
$ok = [WinState]::PrintWindow($script:found, $hdc, 2)
$g.ReleaseHdc($hdc); $g.Dispose()
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)

$bright = 0; $n = 0
for ($y = 0; $y -lt $h2; $y += 10) {
  for ($x = 0; $x -lt $w; $x += 10) {
    $c = $bmp.GetPixel($x,$y)
    if ((($c.R + $c.G + $c.B) / 3) -gt 40) { $bright++ }
    $n++
  }
}
$bmp.Dispose()
Write-Output ("CAPTURED hwnd=" + $script:found + " PrintWindow=" + $ok + " size=" + $w + "x" + $h2 + " bright_share=" + [math]::Round($bright / $n, 3) + " saved=" + $Out)
if ($Topmost) { [void][WinState]::SetWindowPos($script:found, [IntPtr](-2), 0,0,0,0, 0x0013) }