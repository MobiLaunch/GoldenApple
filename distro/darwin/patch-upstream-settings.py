#!/usr/bin/env python3
"""Patch the pinned PureDarwin AppKit Settings app with the CitronOS updater pane.

Only source-backed, exact anchors from PureDarwin v2026.12.1 are accepted.
A changed upstream layout fails the build rather than partially patching it.
"""
from __future__ import annotations
import argparse
import pathlib
import shutil
import subprocess
import sys

EXPECTED_UPSTREAM = "111aea1a549e8a7df05f2bad6e38790393281016"


def replace_once(path: pathlib.Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected one patch anchor, found {count}: {old[:100]!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def append_once(path: pathlib.Path, marker: str, addition: str) -> None:
    text = path.read_text(encoding="utf-8")
    if marker in text:
        raise SystemExit(f"{path}: already patched or unexpected duplicate marker")
    path.write_text(text.rstrip() + "\n\n" + addition.strip() + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, help="PureDarwin checkout root")
    args = parser.parse_args()
    root = pathlib.Path(args.source).resolve()
    settings = root / "src/Userspace/Settings"
    service = settings / "settings-service.c"
    if not settings.is_dir():
        raise SystemExit(f"PureDarwin Settings source not found: {settings}")
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if sha != EXPECTED_UPSTREAM:
        raise SystemExit(f"Expected PureDarwin {EXPECTED_UPSTREAM}, found {sha}")

    # Reuse the exact native glass renderer already built into the Dock.
    # Nix's flake source is Git-filtered, so stage both copied files explicitly.
    glass_root = pathlib.Path(__file__).resolve().parent / "native"
    shutil.copyfile(glass_root / "CitronGlass.h", settings / "CitronGlass.h")
    shutil.copyfile(glass_root / "CitronGlass.m", settings / "CitronGlass.m")
    nix_settings = root / "nix/pkgs/apps/settings.nix"
    replace_once(nix_settings,
        "for f in main.m SettingsView.m SettingsData.m AccountSheet.m SoundPane.m pdwifi.c PDWiFiUI.m pdaccounts_client.c pdsys.c amdgpu_ids.c; do",
        "for f in main.m SettingsView.m CitronGlass.m SettingsData.m AccountSheet.m SoundPane.m pdwifi.c PDWiFiUI.m pdaccounts_client.c pdsys.c amdgpu_ids.c; do")
    if (root / ".git").exists():
        subprocess.run(
            ["git", "-C", str(root), "add", "-N", "--",
             "src/Userspace/Settings/CitronGlass.h",
             "src/Userspace/Settings/CitronGlass.m"],
            check=True,
        )

    replace_once(settings / "SettingsView.h",
        "    NSString *_authUser, *_authPassword;\n",
        "    NSString *_authUser, *_authPassword;\n"
        "    // CitronOS Software Update pane state.\n"
        "    NSString *_updateMessage, *_updateDetails;\n"
        "    BOOL _updateBusy, _updateAvailable;\n"
        "    CGFloat _updateProgress;\n"
        "    NSTimer *_updatePoll;\n"
        "    NSDate *_updateRequestedAt;\n")

    replace_once(settings / "SettingsData.h",
        "int PDSetTimeZoneAsAdmin(NSString *name);\n",
        "int PDSetTimeZoneAsAdmin(NSString *name);\n"
        "// Installs the one fixed, administrator-authorized CitronOS Darwin update.\n"
        "int PDInstallCitronOSUpdate(void);\n")

    append_once(settings / "SettingsData.m",
        "int PDInstallCitronOSUpdate(void)",
        """
// CitronOS Software Update uses the same SecurityAgent authorization as other
// system-wide Settings changes. The helper accepts only this one fixed action.
int PDInstallCitronOSUpdate(void)
{
    return pdsys_set("/@citronos/software-update", "Install", "install");
}
""")

    update_helpers = r'''
// A synthetic, non-file preference: an administrator may authorize one fixed
// CitronOS update action. No command, argument, path or environment comes from
// the requesting app. The executable itself must be a root-owned regular file.
static int
citronos_update_ok(const char *value)
{
    return strcmp(value, "install") == 0;
}

static int
run_citronos_update(const char *key, const char *value)
{
    struct stat st, agent_st;
    pid_t pid;
    int status;

    (void)key;
    if (!citronos_update_ok(value))
        return EINVAL;
    if (lstat("/usr/local/bin/citronos-update", &st) != 0)
        return errno;
    if (!S_ISREG(st.st_mode) || st.st_uid != 0 || (st.st_mode & 022) != 0)
        return EPERM;
    if (lstat("/usr/local/libexec/citronos-darwin-update.py", &agent_st) != 0)
        return errno;
    if (!S_ISREG(agent_st.st_mode) || agent_st.st_uid != 0 || (agent_st.st_mode & 022) != 0)
        return EPERM;

    char *argv[] = { "/usr/local/bin/citronos-update", "install", "--yes", NULL };
    char *envp[] = {
        "PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        "HOME=/var/root",
        "LC_ALL=C",
        NULL
    };
    int err = posix_spawn(&pid, argv[0], NULL, NULL, argv, envp);
    if (err != 0)
        return err;
    while (waitpid(pid, &status, 0) < 0) {
        if (errno != EINTR)
            return errno;
    }
    return WIFEXITED(status) && WEXITSTATUS(status) == 0 ? 0 : EIO;
}
'''
    replace_once(service,
        "static int save_display_mode(const char *key, const char *value);\n"
        "static int save_timezone(const char *key, const char *value);\n",
        update_helpers + "\n"
        "static int save_display_mode(const char *key, const char *value);\n"
        "static int save_timezone(const char *key, const char *value);\n")

    replace_once(service,
        '\t{ "/etc/localtime", "TZ", "", tz_ok, save_timezone },\n};',
        '\t{ "/etc/localtime", "TZ", "", tz_ok, save_timezone },\n'
        '\t/* Synthetic command entry: this never writes a file; it runs one fixed updater action. */\n'
        '\t{ "/@citronos/software-update", "Install", "", citronos_update_ok, run_citronos_update },\n'
        '};')

    view = settings / "SettingsView.m"
    replace_once(view, '#import "SettingsView.h"\\n',
        '#import "SettingsView.h"\\n#import "CitronGlass.h"\\n')

    # Settings cards and row actions share the Dock's native material renderer.
    replace_once(view,
        '    [(darkNow() ? [NSColor colorWithCalibratedWhite:1 alpha:0.06] : rgba(80, 50, 30, 0.1)) setFill];\\n'
        '    [[NSBezierPath bezierPathWithRoundedRect:NSInsetRect(box, -1, -1) xRadius:CARD_R + 1 yRadius:CARD_R + 1] fill];\\n'
        '    [surface() setFill];\\n'
        '    [[NSBezierPath bezierPathWithRoundedRect:box xRadius:CARD_R yRadius:CARD_R] fill];',
        '    CitronGlassDrawSurface(box, darkNow(), CitronGlassMaterialRegular, 16.0, nil, NO);')
    replace_once(view,
        '            [rgb(0xf0, 0xeb, 0xe6) setFill];\\n'
        '            NSRectFill(NSMakeRect(x + 12, ry, w - 24, 1));',
        '            [(darkNow() ? rgba(255, 255, 255, 0.13) : rgba(48, 64, 40, 0.10)) setFill];\\n'
        '            NSRectFill(NSMakeRect(x + 12, ry, w - 24, 1));')
    replace_once(view, '        drawCapsule(b, primary);',
        '        CitronGlassDrawSurface(b, darkNow(), primary ? CitronGlassMaterialTinted : CitronGlassMaterialRegular,\\n'
        '                              11.0, primary ? [accent() colorWithAlphaComponent:0.18] : nil, NO);')
    sections_anchor = (
        '                         @[ @\"session\", NSLocalizedString(@\"Session\", @\"\"), NSLocalizedString(@\"Compositor and windows\", @\"\"), @\"pref-software\" ] ] ],'
    )
    sections_new = (
        '                         @[ @\"session\", NSLocalizedString(@\"Session\", @\"\"), NSLocalizedString(@\"Compositor and windows\", @\"\"), @\"pref-software\" ],\n'
        '                         @[ @\"software\", NSLocalizedString(@\"Software Update\", @\"\"), NSLocalizedString(@\"CitronOS releases\", @\"\"), @\"pref-software\" ] ] ],'
    )
    replace_once(view, sections_anchor, sections_new)

    load_anchor = (
        '    } else if ([pane isEqualToString:@\"users\"]) {\n'
        '        [self loadAccounts];\n'
        '    } else if ([pane isEqualToString:@\"displays\"]) {'
    )
    load_new = (
        '    } else if ([pane isEqualToString:@\"users\"]) {\n'
        '        [self loadAccounts];\n'
        '    } else if ([pane isEqualToString:@\"software\"]) {\n'
        '        [self checkSoftwareUpdate];\n'
        '    } else if ([pane isEqualToString:@\"displays\"]) {'
    )
    replace_once(view, load_anchor, load_new)

    dealloc_anchor = (
        '    [_wifiScan invalidate];\n'
        '    [[NSNotificationCenter defaultCenter] removeObserver:self];'
    )
    dealloc_new = (
        '    [_wifiScan invalidate];\n'
        '    [_updatePoll invalidate];\n'
        '    [_updatePoll release];\n'
        '    [_updateMessage release];\n'
        '    [_updateDetails release];\n'
        '    [_updateRequestedAt release];\n'
        '    [[NSNotificationCenter defaultCenter] removeObserver:self];'
    )
    replace_once(view, dealloc_anchor, dealloc_new)

    pane_methods = r'''
// ---- CitronOS Software Update ------------------------------------------------

- (void)setUpdateMessage:(NSString *)message
{
    [_updateMessage release];
    _updateMessage = [message copy];
}

- (NSDictionary *)citronOSJSONAtPath:(NSString *)path
{
    NSData *data = [NSData dataWithContentsOfFile:path];
    if (data == nil)
        return nil;
    id value = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
    return [value isKindOfClass:[NSDictionary class]] ? value : nil;
}

- (void)checkSoftwareUpdate
{
    if (_updateBusy)
        return;
    if (![[NSFileManager defaultManager] isExecutableFileAtPath:@"/usr/local/bin/citronos-update"]) {
        _updateAvailable = NO;
        [self setUpdateMessage:NSLocalizedString(@"The CitronOS updater is not installed yet. Run the one-time updater bootstrap from the CitronOS Darwin guide.", @"")];
        [self setNeedsDisplay:YES];
        return;
    }

    _updateBusy = YES;
    _updateAvailable = NO;
    [self setUpdateMessage:NSLocalizedString(@"Checking GitHub for the latest CitronOS build…", @"")];
    [self setNeedsDisplay:YES];
    [self retain];

    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
        NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
        NSTask *task = [[NSTask alloc] init];
        NSPipe *pipe = [[NSPipe alloc] init];
        NSString *output = @"";
        int status = -1;

        @try {
            [task setLaunchPath:@"/usr/local/bin/citronos-update"];
            [task setArguments:@[ @"check" ]];
            [task setStandardOutput:pipe];
            [task setStandardError:pipe];
            [task launch];
            NSData *data = [[pipe fileHandleForReading] readDataToEndOfFile];
            output = [[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] autorelease] ?: @"";
            [task waitUntilExit];
            status = (int)[task terminationStatus];
        } @catch (NSException *exception) {
            output = [NSString stringWithFormat:@"Couldn't check for updates: %@", [exception reason] ?: @"unknown error"];
        }

        NSString *result = [output copy];
        [task release];
        [pipe release];
        dispatch_async(dispatch_get_main_queue(), ^{
            _updateBusy = NO;
            _updateAvailable = status == 0 && [result rangeOfString:@"Update available:"].location != NSNotFound;
            NSString *message;
            if (_updateAvailable)
                message = NSLocalizedString(@"A CitronOS update is ready to install.", @"");
            else if (status == 0 && [result rangeOfString:@"up to date"].location != NSNotFound)
                message = NSLocalizedString(@"CitronOS is up to date.", @"");
            else
                message = [[result stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]] length] > 0
                    ? [result stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]]
                    : NSLocalizedString(@"Could not check for updates. Try again.", @"");
            [self setUpdateMessage:message];
            [_updateDetails release];
            _updateDetails = [result copy];
            [self setNeedsDisplay:YES];
            [result release];
            [self release];
        });
        [pool drain];
    });
}

- (void)softwareUpdateTick:(NSTimer *)timer
{
    NSDictionary *status = [self citronOSJSONAtPath:@"/var/run/citronos-update-status.json"];
    if (status == nil || _updateRequestedAt == nil)
        return;
    NSTimeInterval updated = [status[@"updated_at"] doubleValue];
    if (updated + 1.0 < [_updateRequestedAt timeIntervalSince1970])
        return;

    NSString *message = status[@"message"];
    if ([message isKindOfClass:[NSString class]])
        [self setUpdateMessage:message];
    _updateProgress = MIN(MAX([status[@"progress"] doubleValue], 0.0), 1.0);
    [self setNeedsDisplay:YES];
}

- (void)installSoftwareUpdate
{
    if (_updateBusy || !_updateAvailable)
        return;
    _updateBusy = YES;
    _updateProgress = 0.02;
    [_updateRequestedAt release];
    _updateRequestedAt = [[NSDate date] retain];
    [self setUpdateMessage:NSLocalizedString(@"Waiting for administrator authorization…", @"")];
    [_updatePoll invalidate];
    [_updatePoll release];
    _updatePoll = [[NSTimer scheduledTimerWithTimeInterval:0.5 target:self
                                                 selector:@selector(softwareUpdateTick:)
                                                 userInfo:nil repeats:YES] retain];
    [self setNeedsDisplay:YES];
    [self retain];

    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
        int err = PDInstallCitronOSUpdate();
        dispatch_async(dispatch_get_main_queue(), ^{
            [_updatePoll invalidate];
            [_updatePoll release];
            _updatePoll = nil;
            _updateBusy = NO;
            if (err == 0) {
                _updateProgress = 1.0;
                [self setUpdateMessage:NSLocalizedString(@"Update installed. Checking the installed version…", @"")];
            } else if (err == ECANCELED) {
                [self setUpdateMessage:NSLocalizedString(@"Administrator authorization was cancelled.", @"")];
            } else if (err == EAUTH) {
                [self setUpdateMessage:NSLocalizedString(@"Administrator authorization was not granted.", @"")];
            } else {
                NSDictionary *finalStatus = [self citronOSJSONAtPath:@"/var/run/citronos-update-status.json"];
                NSString *detail = finalStatus[@"message"];
                if ([detail isKindOfClass:[NSString class]] && [detail length] > 0)
                    [self setUpdateMessage:detail];
                else
                    [self setUpdateMessage:[NSString stringWithFormat:NSLocalizedString(@"The update could not be installed (error %d).", @""), err]];
            }
            [self setNeedsDisplay:YES];
            [self release];
            if (err == 0)
                [self checkSoftwareUpdate];
        });
    });
}

- (CGFloat)drawSoftwareAt:(CGFloat)y
{
    NSDictionary *installed = [self citronOSJSONAtPath:@"/Library/Application Support/CitronOS/UpdateState.json"];
    NSString *version = installed[@"version"] ?: @"4.0";
    NSString *commit = installed[@"commit"] ?: @"not recorded";
    if ([commit length] > 12)
        commit = [commit substringToIndex:12];
    NSString *current = [NSString stringWithFormat:@"%@ · %@", version, commit];

    y = [self title:NSLocalizedString(@"CitronOS", @"") at:y];
    y = [self lead:NSLocalizedString(@"Keep the Darwin edition current with tested builds from the CitronOS repository.", @"") at:y];
    NSMutableArray *rows = [NSMutableArray array];
    [rows addObject:[self valueRow:NSLocalizedString(@"Installed Build", @"") value:current]];
    [rows addObject:[self valueRow:NSLocalizedString(@"Status", @"") value:_updateMessage ?: NSLocalizedString(@"Not checked yet", @"")]];

    if (_updateBusy) {
        [rows addObject:[self row:22 draw:^(NSRect r) {
            NSRect track = NSMakeRect(NSMinX(r) + 12, NSMidY(r) - 3, NSWidth(r) - 24, 6);
            NSBezierPath *background = [NSBezierPath bezierPathWithRoundedRect:track xRadius:3 yRadius:3];
            [[NSColor colorWithCalibratedWhite:0.55 alpha:0.18] setFill];
            [background fill];
            if (_updateProgress > 0) {
                NSRect fill = track;
                fill.size.width *= _updateProgress;
                [[NSBezierPath bezierPathWithRoundedRect:fill xRadius:3 yRadius:3] fill];
            }
        }]];
    } else {
        [rows addObject:[self buttonRow:NSLocalizedString(@"Check for Updates", @"") note:nil action:^{
            [self checkSoftwareUpdate];
        }]];
        if (_updateAvailable) {
            [rows addObject:[self buttonRow:NSLocalizedString(@"Install Update", @"") note:nil primary:YES action:^{
                [self installSoftwareUpdate];
            }]];
        }
    }

    y = [self card:rows at:y];
    y = [self lead:NSLocalizedString(@"Only CitronOS-managed files are updated. The PureDarwin base, boot files and personal preferences are left alone.", @"") at:y];
    return y;
}
'''
    replace_once(view,
        "- (CGFloat)drawPaneAt:(CGFloat)y\n{",
        pane_methods + "\n- (CGFloat)drawPaneAt:(CGFloat)y\n{")

    replace_once(view,
        '    if ([_pane isEqualToString:@"appearance"])\n',
        '    if ([_pane isEqualToString:@"software"])\n'
        '        return [self drawSoftwareAt:y];\n'
        '    if ([_pane isEqualToString:@"appearance"])\n')

    print("Patched PureDarwin Settings with the CitronOS Software Update pane.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
