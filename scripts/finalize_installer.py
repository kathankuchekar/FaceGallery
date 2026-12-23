"""Build the per-user NSIS package with catalogue-preserving uninstall behavior."""
from pathlib import Path
import re
import subprocess
from verify_installer import RELEASE, verify


def customize(script):
    # Tauri's hooks alone cannot remove the standard app-data checkbox or
    # prevent unconditional deletion of a Run value named after the product.
    def replace_block(start, end, replacement):
        nonlocal script
        if script.count(start) != 1 or script.count(end) != 1:
            raise ValueError("Tauri NSIS template changed. Review the uninstall section.")
        first = script.index(start)
        last = script.index(end, first)
        script = script[:first] + replacement + script[last:]

    if '!define INSTALLMODE "currentUser"' not in script:
        raise ValueError("Expected a per-user installer")
    replace_block(r'!include "pages\uninstall-confirm.nsh"',
                  '!define MUI_PAGE_CUSTOMFUNCTION_PRE un.SkipIfPassive',
                  'Var DeleteAppDataCheckboxState\n')
    replace_block('  ; Delete app data without user interaction',
                  'FunctionEnd\n\n\nSection Uninstall', '')
    replace_block('  ; Removes the Autostart entry', '  !ifmacrodef NSIS_HOOK_POSTUNINSTALL',
                  '''  ${If} $UpdateMode <> 1
    ReadRegStr $0 SHCTX "${MANUPRODUCTKEY}" ""
    ${If} $0 == $INSTDIR
      DeleteRegValue SHCTX "${MANUPRODUCTKEY}" ""
      DeleteRegValue SHCTX "${MANUPRODUCTKEY}" "Installer Language"
      DeleteRegKey /ifempty SHCTX "${MANUPRODUCTKEY}"
      DeleteRegKey /ifempty SHCTX "${MANUKEY}"
    ${EndIf}
  ${EndIf}

''')
    if re.search(r'(?im)^\s*(?:rmdir\s+/r\s|DeleteRegValue\s+HKCU\s+.*\\Run")', script):
        raise ValueError("Unexpected recursive cleanup or startup entry deletion")
    if '/DELETEAPPDATA' in script or 'un.ConfirmShow' in script:
        raise ValueError("Unexpected app-data cleanup")
    return script


if __name__ == "__main__":
    work = RELEASE / "nsis/x64"
    compiler = RELEASE.parent / ".tauri/NSIS-3.13/makensis.exe"
    original = (work / "installer.nsi").read_text("utf8")
    script = work / "facegallery.nsi"
    script.write_text(customize(original), encoding="utf8")
    subprocess.run([compiler, "/V2", "/INPUTCHARSET", "UTF8", script.name], cwd=work, check=True)
    built = work / "nsis-output.exe"
    verify(built)
    built.replace(RELEASE / "bundle/nsis/FaceGallery_0.2.3_x64-setup.exe")
