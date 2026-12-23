#!/usr/bin/env python3
"""Add CitronOS Launchpad to the pinned native PureDarwin Dock."""
from __future__ import annotations
import argparse
import pathlib
import shutil
import subprocess

EXPECTED_UPSTREAM = "111aea1a549e8a7df05f2bad6e38790393281016"

LAUNCHPAD_CLASSES = r"""
@protocol CitronLaunchpadDelegate
- (void)closeLaunchpad;
- (void)launchApplicationAtPath:(NSString *)path;
@end

@interface CitronLaunchpadWindow : NSPanel
@end

@implementation CitronLaunchpadWindow
- (BOOL)canBecomeKeyWindow { return YES; }
- (BOOL)canBecomeMainWindow { return YES; }
@end

@interface CitronLaunchpadSearchField : NSSearchField {
    id<CitronLaunchpadDelegate> _owner;
}
- (void)setOwner:(id<CitronLaunchpadDelegate>)owner;
@end

@implementation CitronLaunchpadSearchField
- (void)setOwner:(id<CitronLaunchpadDelegate>)owner { _owner = owner; }
- (void)keyDown:(NSEvent *)event
{
    if ([event keyCode] == 53) {
        [_owner closeLaunchpad];
        return;
    }
    [super keyDown:event];
}
@end

@interface CitronLaunchpadGrid : NSView {
    NSArray *_apps;
    NSArray *_visible;
    id<CitronLaunchpadDelegate> _owner;
}
- (instancetype)initWithFrame:(NSRect)frame owner:(id<CitronLaunchpadDelegate>)owner apps:(NSArray *)apps;
- (void)setFilter:(NSString *)filter;
@end

@implementation CitronLaunchpadGrid
- (BOOL)isFlipped { return YES; }
- (BOOL)acceptsFirstMouse:(NSEvent *)event { return YES; }

- (instancetype)initWithFrame:(NSRect)frame owner:(id<CitronLaunchpadDelegate>)owner apps:(NSArray *)apps
{
    if ((self = [super initWithFrame:frame]) != nil) {
        _owner = owner;
        _apps = [apps copy];
        _visible = [_apps copy];
        [self setFilter:@""];
    }
    return self;
}

- (void)dealloc
{
    [_apps release];
    [_visible release];
    [super dealloc];
}

- (void)setFilter:(NSString *)filter
{
    NSString *needle = [filter stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    NSMutableArray *items = [NSMutableArray array];
    for (NSDictionary *app in _apps) {
        NSString *name = [app objectForKey:@"name"];
        NSString *path = [app objectForKey:@"path"];
        if ([needle length] == 0 ||
            [name rangeOfString:needle options:NSCaseInsensitiveSearch].location != NSNotFound ||
            [path rangeOfString:needle options:NSCaseInsensitiveSearch].location != NSNotFound)
            [items addObject:app];
    }
    [_visible release];
    _visible = [items copy];
    NSInteger columns = MAX(1, (NSInteger)(NSWidth([self frame]) / 128.0));
    CGFloat rows = ceil((CGFloat)[_visible count] / columns);
    [self setFrameSize:NSMakeSize(NSWidth([self frame]), MAX(240, rows * 112 + 16))];
    [self setNeedsDisplay:YES];
}

- (void)drawRect:(NSRect)dirty
{
    NSRect bounds = [self bounds];
    NSInteger columns = MAX(1, (NSInteger)(NSWidth(bounds) / 128.0));
    BOOL dark = [[NSAppearance currentDrawingAppearance] _isDark];
    NSMutableParagraphStyle *paragraph = [[[NSMutableParagraphStyle alloc] init] autorelease];
    [paragraph setAlignment:NSTextAlignmentCenter];
    [paragraph setLineBreakMode:NSLineBreakByTruncatingTail];
    NSDictionary *attributes = @{
        NSFontAttributeName: [NSFont systemFontOfSize:12 weight:NSFontWeightMedium],
        NSForegroundColorAttributeName: dark ? [NSColor colorWithCalibratedWhite:0.94 alpha:1]
                                             : [NSColor colorWithCalibratedWhite:0.16 alpha:1],
        NSParagraphStyleAttributeName: paragraph
    };

    [[NSColor clearColor] set];
    NSRectFillUsingOperation(bounds, NSCompositeCopy);
    for (NSUInteger index = 0; index < [_visible count]; index++) {
        NSDictionary *app = [_visible objectAtIndex:index];
        NSInteger column = index % columns;
        NSInteger row = index / columns;
        NSRect cell = NSMakeRect(column * 128, row * 112, 128, 112);
        NSImage *icon = [app objectForKey:@"icon"];
        NSRect iconRect = NSMakeRect(NSMinX(cell) + 32, NSMinY(cell) + 7, 64, 64);
        if (icon != nil)
            [icon drawInRect:iconRect fromRect:NSZeroRect operation:NSCompositeSourceOver fraction:1.0];
        [[app objectForKey:@"name"] drawInRect:NSMakeRect(NSMinX(cell) + 5, NSMinY(cell) + 76, 118, 28)
                               withAttributes:attributes];
    }
    if ([_visible count] == 0) {
        NSDictionary *empty = @{
            NSFontAttributeName: [NSFont systemFontOfSize:14],
            NSForegroundColorAttributeName: dark ? [NSColor colorWithCalibratedWhite:0.7 alpha:1]
                                                  : [NSColor colorWithCalibratedWhite:0.42 alpha:1]
        };
        [@"No apps found" drawAtPoint:NSMakePoint(20, 20) withAttributes:empty];
    }
}

- (void)mouseDown:(NSEvent *)event
{
    NSPoint point = [self convertPoint:[event locationInWindow] fromView:nil];
    NSInteger columns = MAX(1, (NSInteger)(NSWidth([self bounds]) / 128.0));
    NSInteger column = (NSInteger)floor(point.x / 128.0);
    NSInteger row = (NSInteger)floor(point.y / 112.0);
    if (column < 0 || column >= columns || row < 0)
        return;
    NSUInteger index = (NSUInteger)(row * columns + column);
    if (index < [_visible count])
        [_owner launchApplicationAtPath:[[_visible objectAtIndex:index] objectForKey:@"path"]];
}
@end

@interface CitronLaunchpadContent : NSView {
    id<CitronLaunchpadDelegate> _owner;
    CitronLaunchpadSearchField *_search;
    CitronGlassButton *_closeButton;
    NSScrollView *_scroll;
    CitronLaunchpadGrid *_grid;
}
- (instancetype)initWithFrame:(NSRect)frame owner:(id<CitronLaunchpadDelegate>)owner apps:(NSArray *)apps;
- (NSView *)searchField;
@end

@implementation CitronLaunchpadContent
- (BOOL)isFlipped { return YES; }

- (instancetype)initWithFrame:(NSRect)frame owner:(id<CitronLaunchpadDelegate>)owner apps:(NSArray *)apps
{
    if ((self = [super initWithFrame:frame]) != nil) {
        _owner = owner;
        CGFloat width = NSWidth(frame), height = NSHeight(frame);
        CGFloat searchWidth = MIN(315, width - 106);
        _search = [[CitronLaunchpadSearchField alloc] initWithFrame:NSMakeRect(width - searchWidth - 74, 28, searchWidth, 34)];
        [_search setOwner:owner];
        [_search setPlaceholderString:@"Search apps"];
        [_search setFont:[NSFont systemFontOfSize:13]];
        [_search setDelegate:(id)self];
        [self addSubview:_search];

        _closeButton = [[CitronGlassButton alloc] initWithFrame:NSMakeRect(width - 58, 28, 32, 32)];
        [_closeButton setTitle:@"×"];
        [_closeButton setFont:[NSFont systemFontOfSize:18 weight:NSFontWeightMedium]];
        [_closeButton setToolTip:@"Close Launchpad"];
        [_closeButton setTarget:owner];
        [_closeButton setAction:@selector(closeLaunchpad)];
        [_closeButton setGlassMaterial:CitronGlassMaterialTinted];
        [_closeButton setGlassCornerRadius:16];
        [_closeButton setGlassTintColor:[NSColor colorWithCalibratedRed:0.50 green:0.84 blue:0.22 alpha:0.12]];
        [self addSubview:_closeButton];

        _scroll = [[NSScrollView alloc] initWithFrame:NSMakeRect(26, 92, width - 52, height - 112)];
        [_scroll setBorderType:NSNoBorder];
        [_scroll setDrawsBackground:NO];
        [_scroll setHasVerticalScroller:YES];
        [_scroll setAutohidesScrollers:YES];
        _grid = [[CitronLaunchpadGrid alloc] initWithFrame:NSMakeRect(0, 0, width - 72, 240) owner:owner apps:apps];
        [_scroll setDocumentView:_grid];
        [self addSubview:_scroll];
    }
    return self;
}

- (void)dealloc
{
    [_search release];
    [_closeButton release];
    [_scroll release];
    [_grid release];
    [super dealloc];
}

- (NSView *)searchField { return _search; }

- (void)controlTextDidChange:(NSNotification *)note
{
    [_grid setFilter:[_search stringValue]];
}

- (void)drawRect:(NSRect)dirty
{
    BOOL dark = [[NSAppearance currentDrawingAppearance] _isDark];
    NSRect bounds = [self bounds];
    NSBezierPath *panel = [NSBezierPath bezierPathWithRoundedRect:NSInsetRect(bounds, 0.5, 0.5) xRadius:25 yRadius:25];
    [(dark ? [NSColor colorWithCalibratedWhite:0.08 alpha:0.93] : [NSColor colorWithCalibratedWhite:1 alpha:0.92]) setFill];
    [panel fill];
    [(dark ? [NSColor colorWithCalibratedWhite:1 alpha:0.14] : [NSColor colorWithCalibratedWhite:0 alpha:0.09]) setStroke];
    [panel setLineWidth:1];
    [panel stroke];

    NSDictionary *title = @{
        NSFontAttributeName: [NSFont systemFontOfSize:25 weight:NSFontWeightSemibold],
        NSForegroundColorAttributeName: dark ? [NSColor whiteColor] : [NSColor colorWithCalibratedWhite:0.12 alpha:1]
    };
    NSDictionary *subtitle = @{
        NSFontAttributeName: [NSFont systemFontOfSize:12],
        NSForegroundColorAttributeName: dark ? [NSColor colorWithCalibratedWhite:0.75 alpha:1] : [NSColor colorWithCalibratedWhite:0.4 alpha:1]
    };
    [@"Applications" drawAtPoint:NSMakePoint(32, 26) withAttributes:title];
    [@"Your apps, ready when you are." drawAtPoint:NSMakePoint(34, 61) withAttributes:subtitle];
}
@end

"""


LAUNCHPAD_METHODS = r"""
- (NSArray *)launchpadApps
{
    NSFileManager *fm = [NSFileManager defaultManager];
    NSMutableArray *apps = [NSMutableArray array];
    NSMutableSet *seen = [NSMutableSet set];
    for (NSString *root in @[@"/Applications", @"/System/Applications"]) {
        BOOL directory = NO;
        if (![fm fileExistsAtPath:root isDirectory:&directory] || !directory)
            continue;
        NSDirectoryEnumerator *enumerator = [fm enumeratorAtPath:root];
        NSString *relative;
        while ((relative = [enumerator nextObject]) != nil) {
            if (![[[relative pathExtension] lowercaseString] isEqualToString:@"app"])
                continue;
            [enumerator skipDescendants];
            NSString *path = [root stringByAppendingPathComponent:relative];
            if ([seen containsObject:path])
                continue;
            [seen addObject:path];
            NSBundle *bundle = [NSBundle bundleWithPath:path];
            NSDictionary *info = [bundle infoDictionary];
            if ([[info objectForKey:@"LSUIElement"] boolValue] || [[info objectForKey:@"LSBackgroundOnly"] boolValue])
                continue;
            NSString *name = [info objectForKey:@"CFBundleDisplayName"];
            if (![name isKindOfClass:[NSString class]] || [name length] == 0)
                name = [info objectForKey:@"CFBundleName"];
            if (![name isKindOfClass:[NSString class]] || [name length] == 0)
                name = [[path lastPathComponent] stringByDeletingPathExtension];
            NSImage *icon = [[[NSWorkspace sharedWorkspace] iconForFile:path] copy];
            if (icon == nil)
                continue;
            [icon setSize:NSMakeSize(64, 64)];
            [apps addObject:@{@"path":path, @"name":name, @"icon":icon}];
            [icon release];
        }
    }
    [apps sortUsingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) {
        return [[a objectForKey:@"name"] localizedCaseInsensitiveCompare:[b objectForKey:@"name"]];
    }];
    return apps;
}

- (void)closeLaunchpad
{
    [_launchpadPanel orderOut:nil];
}

- (void)launchApplicationAtPath:(NSString *)path
{
    if ([[NSWorkspace sharedWorkspace] launchApplication:path])
        [self closeLaunchpad];
    else
        NSLog(@"Dock: Launchpad could not launch %@", path);
}

- (void)toggleLaunchpad
{
    if (_launchpadPanel != nil && [_launchpadPanel isVisible]) {
        [self closeLaunchpad];
        return;
    }
    if (_launchpadPanel == nil) {
        NSRect visible = [[NSScreen mainScreen] visibleFrame];
        CGFloat width = MIN(920, MAX(320, NSWidth(visible) - 40));
        CGFloat height = MIN(680, MAX(320, NSHeight(visible) - 40));
        NSRect frame = NSMakeRect(NSMidX(visible) - width / 2, NSMidY(visible) - height / 2, width, height);
        _launchpadPanel = [[CitronLaunchpadWindow alloc] initWithContentRect:frame
            styleMask:NSBorderlessWindowMask backing:NSBackingStoreBuffered defer:NO];
        [_launchpadPanel setLevel:NSFloatingWindowLevel];
        [_launchpadPanel setOpaque:NO];
        [_launchpadPanel setBackgroundColor:[NSColor clearColor]];
        [_launchpadPanel setHasShadow:YES];
        [_launchpadPanel setHidesOnDeactivate:YES];
        [_launchpadPanel setCollectionBehavior:NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary];
        [_launchpadPanel _setBackgroundBlurInset:0 radius:26];
        CitronLaunchpadContent *content = [[CitronLaunchpadContent alloc]
            initWithFrame:NSMakeRect(0, 0, width, height) owner:self apps:[self launchpadApps]];
        [_launchpadPanel setContentView:content];
        [content release];
    }
    [NSApp activateIgnoringOtherApps:YES];
    [_launchpadPanel makeKeyAndOrderFront:nil];
    [_launchpadPanel makeFirstResponder:[(CitronLaunchpadContent *)[_launchpadPanel contentView] searchField]];
}

"""


# Apply the shared glass material to the Launchpad content class before it is
# inserted into upstream main.m (the class itself lives in this patch payload).
LAUNCHPAD_CLASSES = LAUNCHPAD_CLASSES.replace(
    "@interface CitronLaunchpadContent : NSView {",
    "@interface CitronLaunchpadContent : CitronGlassView {")
LAUNCHPAD_CLASSES = LAUNCHPAD_CLASSES.replace(
    "    if ((self = [super initWithFrame:frame]) != nil) {\n        _owner = owner;\n        CGFloat width = NSWidth(frame), height = NSHeight(frame);",
    "    if ((self = [super initWithFrame:frame]) != nil) {\n        [self setMaterial:CitronGlassMaterialClear];\n        [self setCornerRadius:26];\n        [self setTintColor:[NSColor colorWithCalibratedRed:0.50 green:0.84 blue:0.22 alpha:0.10]];\n        _owner = owner;\n        CGFloat width = NSWidth(frame), height = NSHeight(frame);")
LAUNCHPAD_CLASSES = LAUNCHPAD_CLASSES.replace(
    "    BOOL dark = [[NSAppearance currentDrawingAppearance] _isDark];\n    NSRect bounds = [self bounds];\n    NSBezierPath *panel = [NSBezierPath bezierPathWithRoundedRect:NSInsetRect(bounds, 0.5, 0.5) xRadius:25 yRadius:25];\n    [(dark ? [NSColor colorWithCalibratedWhite:0.08 alpha:0.93] : [NSColor colorWithCalibratedWhite:1 alpha:0.92]) setFill];\n    [panel fill];\n    [(dark ? [NSColor colorWithCalibratedWhite:1 alpha:0.14] : [NSColor colorWithCalibratedWhite:0 alpha:0.09]) setStroke];\n    [panel setLineWidth:1];\n    [panel stroke];",
    "    BOOL dark = [[NSAppearance currentDrawingAppearance] _isDark];\n    [super drawRect:dirty];")



def replace_once(path: pathlib.Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected one patch anchor, found {count}: {old[:100]!r}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, help="Pinned PureDarwin checkout root")
    parser.add_argument("--icon", required=True, type=pathlib.Path, help="CitronOS Applications tile SVG")
    parser.add_argument("--glass-dir", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent / "native", help="CitronOS native glass source directory")
    args = parser.parse_args()
    root = pathlib.Path(args.source).resolve()
    dock = root / "src/Userspace/Dock"
    main_source = dock / "main.m"
    resources = dock / "Resources"
    strings = dock / "en.lproj/Localizable.strings"
    if not main_source.is_file() or not resources.is_dir() or not strings.is_file():
        raise SystemExit("Pinned PureDarwin Dock source tree is incomplete.")
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if sha != EXPECTED_UPSTREAM:
        raise SystemExit(f"Expected PureDarwin {EXPECTED_UPSTREAM}, found {sha}")
    if not args.icon.is_file():
        raise SystemExit(f"CitronOS Applications icon is missing: {args.icon}")
    glass_header = args.glass_dir / "CitronGlass.h"
    glass_implementation = args.glass_dir / "CitronGlass.m"
    if not glass_header.is_file() or not glass_implementation.is_file():
        raise SystemExit(f"CitronOS native glass sources are incomplete: {args.glass_dir}")
    nix_dock = root / "nix/pkgs/apps/dock.nix"
    if not nix_dock.is_file():
        raise SystemExit(f"Pinned PureDarwin Dock build definition is missing: {nix_dock}")

    replace_once(main_source,
        '        @[ NSLocalizedString(@"Files", @""), @"files", @"/System/Library/CoreServices/Finder.app" ],\n',
        '        @[ NSLocalizedString(@"Files", @""), @"files", @"/System/Library/CoreServices/Finder.app" ],\n'
        '        @[ NSLocalizedString(@"Launchpad", @""), @"applications", @"/Applications" ],\n')
    replace_once(main_source,
        '            if ([item->path length] > 0)\n'
        '                item->executable = [[[[NSBundle bundleWithPath:item->path] executablePath] lastPathComponent] retain];\n',
        '            if ([item->path isEqualToString:@"/Applications"])\n'
        '                item->executable = [@"CitronApplications" retain];\n'
        '            else if ([item->path length] > 0)\n'
        '                item->executable = [[[[NSBundle bundleWithPath:item->path] executablePath] lastPathComponent] retain];\n')
    replace_once(main_source,
        '    if (item->trash) {\n'
        '        [self openTrash:nil];\n'
        '        return;\n'
        '    }\n',
        '    if ([item->path isEqualToString:@"/Applications"]) {\n'
        '        [self toggleLaunchpad];\n'
        '        return;\n'
        '    }\n'
        '    if (item->trash) {\n'
        '        [self openTrash:nil];\n'
        '        return;\n'
        '    }\n')
    replace_once(main_source,
        '    if (!installed)\n'
        '        return nil;\n',
        '    if ([item->path isEqualToString:@"/Applications"]) {\n'
        '        menuItem(menu, NSLocalizedString(@"Open", @""), @selector(openItem:), self, item);\n'
        '        [menu addItem:[NSMenuItem separatorItem]];\n'
        '        menuItem(menu, NSLocalizedString(@"Show in Finder", @""), @selector(showApplicationsInFinder:), self, item);\n'
        '        return menu;\n'
        '    }\n'
        '    if (!installed)\n'
        '        return nil;\n')
    replace_once(main_source,
        '                               @"/Applications/Image Viewer.app", @"/Applications/Utilities/Screenshot.app", @"/Applications/Utilities/Disks.app" ])',
        '                               @"/Applications/Image Viewer.app", @"/Applications/Utilities/Screenshot.app", @"/Applications/Utilities/Disks.app",\n'
        '                               @"/Applications" ])')
    replace_once(main_source,
        '#import "PDDesktopPicture.h"\n',
        '#import "PDDesktopPicture.h"\n#import "CitronGlass.h"\n')
    replace_once(main_source,
        '@interface DockController : NSObject <DockBarDelegate> {\n',
        LAUNCHPAD_CLASSES + '@interface DockController : NSObject <DockBarDelegate, CitronLaunchpadDelegate> {\n')
    replace_once(main_source,
        '    int _prefsToken;\n}\n- (void)reopenProcess:(pid_t)pid;\n@end',
        '    int _prefsToken;\n    CitronLaunchpadWindow *_launchpadPanel;\n}\n- (void)reopenProcess:(pid_t)pid;\n- (void)toggleLaunchpad;\n- (void)showApplicationsInFinder:(id)sender;\n@end')
    replace_once(main_source, '@implementation DockController\n', '@implementation DockController\n' + LAUNCHPAD_METHODS)
    replace_once(main_source,
        '- (void)showItemInFinder:(NSMenuItem *)sender\n{\n',
        '- (void)showApplicationsInFinder:(id)sender\n{\n    [self openInFinder:@"/Applications" selecting:nil];\n}\n\n- (void)showItemInFinder:(NSMenuItem *)sender\n{\n')
    if "Launchpad" not in strings.read_text(encoding="utf-8"):
        with strings.open("a", encoding="utf-8") as stream:
            stream.write('\n/* CitronOS Launchpad tile. */\n"Launchpad" = "Launchpad";\n')
    replace_once(nix_dock,
        "    for f in main.m; do\n",
        "    for f in main.m CitronGlass.m; do\n")
    for source, target_name in ((glass_header, "CitronGlass.h"), (glass_implementation, "CitronGlass.m")):
        target_source = dock / target_name
        if target_source.exists():
            raise SystemExit(f"Refusing to overwrite unexpected upstream source: {target_source}")
        shutil.copyfile(source, target_source)

    target = resources / "applications.svg"
    if target.exists():
        raise SystemExit(f"Refusing to overwrite unexpected upstream resource: {target}")
    shutil.copyfile(args.icon, target)

    # Nix flakes snapshot Git-visible files only. Mark every copied source and
    # resource intent-to-add so the patched Dock build includes its glass code
    # and the CitronOS Applications tile icon in the flake source snapshot.
    if (root / ".git").exists():
        subprocess.run(
            ["git", "-C", str(root), "add", "-N", "--",
             "src/Userspace/Dock/CitronGlass.h",
             "src/Userspace/Dock/CitronGlass.m",
             "src/Userspace/Dock/Resources/applications.svg"],
            check=True,
        )
    print("Patched PureDarwin Dock with the searchable CitronOS Launchpad.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
