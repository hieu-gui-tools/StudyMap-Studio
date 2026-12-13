"""Generate multi-resolution app icons, Windows run.vbs launcher, and Desktop shortcut."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

ICO_SIZES = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]


def get_windows_desktop_dir() -> Path:
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
        capture_output=True,
        text=True,
        check=False,
        shell=False,
    )
    out = res.stdout.strip()
    if out and Path(out).is_dir():
        return Path(out)
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"


def render_app_icon_image(size: int = 512) -> Image.Image:
    """Draw crisp high-contrast StudyMap Studio icon (Left-to-Right progressive tree)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(size * 0.05)
    radius = int(size * 0.22)
    # Outer deep ocean-teal rounded squircle
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(11, 110, 140, 255),
        outline=(56, 189, 248, 255),
        width=max(4, int(size * 0.025)),
    )
    # Subtle inner top highlight band
    inner_pad = int(size * 0.09)
    draw.rounded_rectangle(
        [inner_pad, inner_pad, size - inner_pad, size - inner_pad],
        radius=int(radius * 0.85),
        fill=(15, 92, 120, 255),
    )

    # Progressive Horizontal Tree graphic (Root left -> 3 glowing branches right)
    line_w = max(6, int(size * 0.036))
    root_cx, root_cy = int(size * 0.27), int(size * 0.50)
    targets = [
        (int(size * 0.72), int(size * 0.27), (125, 211, 252, 255)),
        (int(size * 0.76), int(size * 0.50), (110, 231, 183, 255)),
        (int(size * 0.72), int(size * 0.73), (253, 224, 71, 255)),
    ]

    mid_x = int(size * 0.49)
    for tx, ty, col in targets:
        draw.line([(root_cx, root_cy), (mid_x, root_cy), (mid_x, ty), (tx, ty)], fill=col, width=line_w, joint="curve")

    # Root node pill
    r_w, r_h = int(size * 0.14), int(size * 0.14)
    draw.rounded_rectangle(
        [root_cx - r_w, root_cy - r_h, root_cx + r_w, root_cy + r_h],
        radius=int(size * 0.05),
        fill=(255, 255, 255, 255),
        outline=(14, 165, 233, 255),
        width=max(3, int(size * 0.02)),
    )
    # Inner dot inside root
    ir = int(size * 0.048)
    draw.ellipse([root_cx - ir, root_cy - ir, root_cx + ir, root_cy + ir], fill=(11, 110, 140, 255))

    # Child node cards
    c_w, c_h = int(size * 0.10), int(size * 0.075)
    for tx, ty, col in targets:
        draw.rounded_rectangle(
            [tx - c_w, ty - c_h, tx + c_w, ty + c_h],
            radius=int(size * 0.035),
            fill=(255, 255, 255, 255),
            outline=col,
            width=max(2, int(size * 0.016)),
        )

    return img


def save_multi_res_icons(project_root: Path) -> tuple[Path, Path]:
    img = render_app_icon_image(512)
    assets_dir = project_root / "assets"
    res_icons_dir = project_root / "resources" / "icons"
    assets_dir.mkdir(parents=True, exist_ok=True)
    res_icons_dir.mkdir(parents=True, exist_ok=True)

    png_path = assets_dir / "app_icon.png"
    ico_path = assets_dir / "app_icon.ico"

    img_256 = img.resize((256, 256), Image.Resampling.LANCZOS)
    img_256.save(png_path, format="PNG")
    img_256.save(res_icons_dir / "app_icon.png", format="PNG")

    img.save(ico_path, format="ICO", sizes=ICO_SIZES)
    img.save(res_icons_dir / "app_icon.ico", format="ICO", sizes=ICO_SIZES)
    return ico_path, png_path


def write_run_vbs(project_root: Path) -> Path:
    """Create Windows run.vbs using intWindowStyle = 1 (SW_SHOWNORMAL) for pythonw.exe."""
    vbs_path = project_root / "run.vbs"
    content = (
        'Option Explicit\n'
        'Dim fso, shell, rootDir, pythonwExe, pythonExe, mainPy, cmd\n'
        'Set fso = CreateObject("Scripting.FileSystemObject")\n'
        'Set shell = CreateObject("WScript.Shell")\n'
        'rootDir = fso.GetParentFolderName(WScript.ScriptFullName)\n'
        'shell.CurrentDirectory = rootDir\n'
        'pythonwExe = rootDir & "\\.venv\\Scripts\\pythonw.exe"\n'
        'pythonExe = rootDir & "\\.venv\\Scripts\\python.exe"\n'
        'mainPy = rootDir & "\\main.py"\n'
        'If fso.FileExists(pythonwExe) Then\n'
        '    cmd = Chr(34) & pythonwExe & Chr(34) & " " & Chr(34) & mainPy & Chr(34)\n'
        '    shell.Run cmd, 1, False\n'
        'ElseIf fso.FileExists(pythonExe) Then\n'
        '    cmd = Chr(34) & pythonExe & Chr(34) & " " & Chr(34) & mainPy & Chr(34)\n'
        '    shell.Run cmd, 0, False\n'
        'Else\n'
        '    cmd = "uv run python " & Chr(34) & mainPy & Chr(34)\n'
        '    shell.Run cmd, 0, False\n'
        'End If\n'
    )
    vbs_path.write_text(content, encoding="utf-8")
    return vbs_path


def create_desktop_shortcut(
    app_name: str,
    project_root: Path,
    vbs_path: Path,
    ico_path: Path,
) -> Path:
    desktop = get_windows_desktop_dir()
    lnk_path = desktop / f"{app_name}.lnk"
    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut('{lnk_path}'); "
        "$sc.TargetPath = 'wscript.exe'; "
        f"$sc.Arguments = '\"{vbs_path}\"'; "
        f"$sc.WorkingDirectory = '{project_root}'; "
        f"$sc.IconLocation = '{ico_path},0'; "
        f"$sc.Description = '{app_name} — Organize Knowledge. Visualize Learning.'; "
        "$sc.Save(); "
        "Add-Type -Namespace Win32 -Name Shell -MemberDefinition "
        "'[DllImport(\"shell32.dll\")] public static extern void SHChangeNotify(int e, int f, IntPtr i1, IntPtr i2);'; "
        "[Win32.Shell]::SHChangeNotify(0x08000000, 0x0000, [IntPtr]::Zero, [IntPtr]::Zero)"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True, shell=False)
    return lnk_path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    ico_path, png_path = save_multi_res_icons(project_root)
    vbs_path = write_run_vbs(project_root)
    lnk_path = create_desktop_shortcut("StudyMap Studio", project_root, vbs_path, ico_path)
    print(f"Generated ICO: {ico_path}")
    print(f"Generated PNG: {png_path}")
    print(f"Generated VBS: {vbs_path}")
    print(f"Created Shortcut: {lnk_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
