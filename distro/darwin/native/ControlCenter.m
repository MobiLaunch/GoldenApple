/*
 * ControlCenter.m - CitronOS quick controls for the native MenuBar.
 * Uses the same PDWiFi and CoreAudio interfaces as PureDarwin's native menus.
 * Wi-Fi passwords are entered by PDWiFi's native join sheet, never a subprocess.
 */
#import "ControlCenter.h"
#import "CitronGlass.h"
#import "PDWiFiUI.h"
#import "WiFiMenu.h"
#import "SoundMenu.h"
#import <CoreAudio/CoreAudio.h>
#import <CoreFoundation/CoreFoundation.h>
#import <dispatch/dispatch.h>

#define CCWidth 344
#define CCHeight 268
#define CCMenuWidth 292

NSString *const ControlCenterChangedNotification = @"ControlCenterChangedNotification";

static BOOL ccDark(void)
{
    CFPropertyListRef style = CFPreferencesCopyAppValue(CFSTR("AppleInterfaceStyle"), kCFPreferencesAnyApplication);
    if (style == NULL)
        return NO;
    BOOL dark = CFGetTypeID(style) == CFStringGetTypeID() && [(NSString *)style isEqualToString:@"Dark"];
    CFRelease(style);
    return dark;
}

static NSFont *ccFont(NSString *name, CGFloat size)
{
    return [NSFont fontWithName:name size:size] ?: [NSFont systemFontOfSize:size];
}

static NSTextField *ccLabel(NSRect frame, NSString *value, CGFloat size, NSString *fontName)
{
    NSTextField *field = [[NSTextField alloc] initWithFrame:frame];
    [field setEditable:NO];
    [field setSelectable:NO];
    [field setBordered:NO];
    [field setDrawsBackground:NO];
    [field setUsesSingleLineMode:YES];
    [field setLineBreakMode:NSLineBreakByTruncatingTail];
    [field setFont:ccFont(fontName, size)];
    [field setTextColor:ccDark() ? [NSColor colorWithCalibratedWhite:0.94 alpha:1.0]
                                 : [NSColor colorWithCalibratedWhite:0.12 alpha:1.0]];
    [field setStringValue:value];
    return field;
}

static CitronGlassButton *ccButton(NSRect frame, NSString *title, id target, SEL action, BOOL accented)
{
    CitronGlassButton *button = [[CitronGlassButton alloc] initWithFrame:frame];
    [button setTitle:title];
    [button setFont:ccFont(@"Inter-SemiBold", 11.5)];
    [button setTarget:target];
    [button setAction:action];
    [button setGlassMaterial:CitronGlassMaterialTinted];
    [button setGlassCornerRadius:10.0];
    [button setGlassTintColor:accented ? [NSColor colorWithCalibratedRed:0.28 green:0.55 blue:0.27 alpha:0.20] : nil];
    [button setAccessibilityLabel:title];
    [button setFocusRingType:NSFocusRingTypeExterior];
    return button;
}

static AudioDeviceID ccDefaultOutput(void)
{
    AudioDeviceID device = kAudioObjectUnknown;
    AudioObjectPropertyAddress address = {
        kAudioHardwarePropertyDefaultOutputDevice,
        kAudioObjectPropertyScopeGlobal,
        kAudioObjectPropertyElementMain
    };
    UInt32 size = sizeof(device);
    if (AudioObjectGetPropertyData(kAudioObjectSystemObject, &address, 0, NULL, &size, &device) != noErr)
        return kAudioObjectUnknown;
    return device;
}

static NSString *ccOutputName(AudioDeviceID device)
{
    if (device == kAudioObjectUnknown)
        return NSLocalizedString(@"No output device", @"");
    AudioObjectPropertyAddress address = {
        kAudioDevicePropertyName,
        kAudioObjectPropertyScopeGlobal,
        kAudioObjectPropertyElementMain
    };
    CFStringRef name = NULL;
    UInt32 size = sizeof(name);
    if (AudioObjectGetPropertyData(device, &address, 0, NULL, &size, &name) != noErr || name == NULL)
        return NSLocalizedString(@"Output device", @"");
    return [(NSString *)name autorelease];
}

static BOOL ccGetVolume(AudioDeviceID device, Float32 *volume)
{
    if (device == kAudioObjectUnknown || volume == NULL)
        return NO;
    AudioObjectPropertyAddress address = {
        kAudioDevicePropertyVolumeScalar,
        kAudioObjectPropertyScopeOutput,
        kAudioObjectPropertyElementMain
    };
    UInt32 size = sizeof(*volume);
    return AudioObjectGetPropertyData(device, &address, 0, NULL, &size, volume) == noErr;
}

static BOOL ccGetMuted(AudioDeviceID device, UInt32 *muted)
{
    if (device == kAudioObjectUnknown || muted == NULL)
        return NO;
    AudioObjectPropertyAddress address = {
        kAudioDevicePropertyMute,
        kAudioObjectPropertyScopeOutput,
        kAudioObjectPropertyElementMain
    };
    UInt32 size = sizeof(*muted);
    return AudioObjectGetPropertyData(device, &address, 0, NULL, &size, muted) == noErr;
}

static void ccSetMuted(AudioDeviceID device, UInt32 muted)
{
    if (device == kAudioObjectUnknown)
        return;
    AudioObjectPropertyAddress address = {
        kAudioDevicePropertyMute,
        kAudioObjectPropertyScopeOutput,
        kAudioObjectPropertyElementMain
    };
    AudioObjectSetPropertyData(device, &address, 0, NULL, sizeof(muted), &muted);
}

static void ccSetVolume(AudioDeviceID device, Float32 volume)
{
    if (device == kAudioObjectUnknown)
        return;
    AudioObjectPropertyAddress address = {
        kAudioDevicePropertyVolumeScalar,
        kAudioObjectPropertyScopeOutput,
        kAudioObjectPropertyElementMain
    };
    AudioObjectSetPropertyData(device, &address, 0, NULL, sizeof(volume), &volume);
}

@interface ControlCenterPanel : NSPanel
@end
@implementation ControlCenterPanel
- (BOOL)canBecomeKeyWindow { return YES; }
- (BOOL)canBecomeMainWindow { return NO; }
@end

@interface ControlCenter (Actions)
- (void)toggleWiFi:(id)sender;
- (void)openWiFiMenu:(id)sender;
- (void)toggleMute:(id)sender;
- (void)setVolume:(id)sender;
- (void)openSoundMenu:(id)sender;
- (void)openSettings:(id)sender;
- (void)refresh:(NSNotification *)note;
@end

@interface ControlCenterView : NSView {
    NSTextField *_wifiSummary;
    CitronGlassButton *_wifiToggle;
    CitronGlassButton *_wifiDetails;
    NSTextField *_soundSummary;
    CitronGlassButton *_muteToggle;
    NSSlider *_volumeSlider;
    CitronGlassButton *_soundDetails;
}
- (id)initWithFrame:(NSRect)frame owner:(ControlCenter *)owner;
- (void)refresh;
@end

@implementation ControlCenterView

- (id)initWithFrame:(NSRect)frame owner:(ControlCenter *)owner
{
    if ((self = [super initWithFrame:frame]) == nil)
        return nil;

    NSTextField *title = ccLabel(NSMakeRect(18, 14, 260, 24),
                                 NSLocalizedString(@"Control Center", @""), 16, @"Inter-SemiBold");
    NSTextField *subtitle = ccLabel(NSMakeRect(19, 38, 260, 16),
                                   NSLocalizedString(@"Quick controls", @""), 10.5, @"Inter-Regular");
    [subtitle setTextColor:ccDark() ? [NSColor colorWithCalibratedWhite:0.68 alpha:1]
                                   : [NSColor colorWithCalibratedWhite:0.42 alpha:1]];
    [self addSubview:title];
    [self addSubview:subtitle];
    [title release];
    [subtitle release];

    _wifiSummary = ccLabel(NSMakeRect(26, 94, 130, 20), @"", 10.5, @"Inter-Regular");
    _soundSummary = ccLabel(NSMakeRect(190, 94, 130, 20), @"", 10.5, @"Inter-Regular");
    [self addSubview:_wifiSummary];
    [self addSubview:_soundSummary];
    [_wifiSummary release];
    [_soundSummary release];

    _wifiToggle = ccButton(NSMakeRect(25, 120, 132, 29), @"Wi-Fi", owner, @selector(toggleWiFi:), YES);
    [_wifiToggle setButtonType:NSPushOnPushOffButton];
    _wifiDetails = ccButton(NSMakeRect(25, 155, 132, 27), NSLocalizedString(@"Networks…", @""), owner, @selector(openWiFiMenu:), NO);
    _muteToggle = ccButton(NSMakeRect(189, 120, 132, 29), NSLocalizedString(@"Mute", @""), owner, @selector(toggleMute:), NO);
    [_muteToggle setButtonType:NSPushOnPushOffButton];
    _soundDetails = ccButton(NSMakeRect(189, 155, 132, 27), NSLocalizedString(@"Output devices…", @""), owner, @selector(openSoundMenu:), NO);
    [self addSubview:_wifiToggle];
    [self addSubview:_wifiDetails];
    [self addSubview:_muteToggle];
    [self addSubview:_soundDetails];
    [_wifiToggle release];
    [_wifiDetails release];
    [_muteToggle release];
    [_soundDetails release];

    _volumeSlider = [[NSSlider alloc] initWithFrame:NSMakeRect(190, 184, 130, 18)];
    [_volumeSlider setMinValue:0.0];
    [_volumeSlider setMaxValue:1.0];
    [_volumeSlider setContinuous:YES];
    [_volumeSlider setControlSize:NSControlSizeSmall];
    [_volumeSlider setTarget:owner];
    [_volumeSlider setAction:@selector(setVolume:)];
    [_volumeSlider setAccessibilityLabel:NSLocalizedString(@"Output volume", @"")];
    [self addSubview:_volumeSlider];
    [_volumeSlider release];

    CitronGlassButton *settings = ccButton(NSMakeRect(14, 212, 316, 38),
                                           NSLocalizedString(@"Open Settings…", @""), owner, @selector(openSettings:), NO);
    [self addSubview:settings];
    [settings release];

    [self refresh];
    return self;
}

- (BOOL)isFlipped { return YES; }

- (void)drawRect:(NSRect)dirty
{
    NSRect bounds = [self bounds];
    [[NSColor clearColor] set];
    NSRectFillUsingOperation(bounds, NSCompositeCopy);
    CitronGlassDrawSurface(NSInsetRect(bounds, 0.5, 0.5), ccDark(), CitronGlassMaterialRegular, 22.0, nil, NO);
    CitronGlassDrawSurface(NSMakeRect(14, 64, 153, 132), ccDark(), CitronGlassMaterialRegular, 16.0, nil, NO);
    CitronGlassDrawSurface(NSMakeRect(177, 64, 153, 132), ccDark(), CitronGlassMaterialRegular, 16.0, nil, NO);
}

- (void)refresh
{
    PDWiFi *wifi = [PDWiFi shared];
    NSString *wifiText = NSLocalizedString(@"Unavailable", @"");
    if (wifi.hardware) {
        if (!wifi.powered)
            wifiText = NSLocalizedString(@"Off", @"");
        else if (wifi.current)
            wifiText = wifi.current.ssid ?: NSLocalizedString(@"Connected", @"");
        else
            wifiText = NSLocalizedString(@"Not connected", @"");
    }
    [_wifiSummary setStringValue:wifiText];
    [_wifiToggle setTitle:wifi.powered ? NSLocalizedString(@"Wi-Fi On", @"") : NSLocalizedString(@"Wi-Fi Off", @"")];
    [_wifiToggle setState:wifi.hardware && wifi.powered ? NSOnState : NSOffState];
    [_wifiToggle setEnabled:wifi.hardware];
    [_wifiDetails setEnabled:wifi.hardware];

    AudioDeviceID device = ccDefaultOutput();
    Float32 volume = 0.0f;
    UInt32 muted = 0;
    BOOL hasVolume = ccGetVolume(device, &volume);
    BOOL hasMute = ccGetMuted(device, &muted);
    [_soundSummary setStringValue:ccOutputName(device)];
    [_muteToggle setTitle:(hasMute && muted) ? NSLocalizedString(@"Unmute", @"") : NSLocalizedString(@"Mute", @"")];
    [_muteToggle setAccessibilityLabel:(hasMute && muted) ? NSLocalizedString(@"Unmute", @"") : NSLocalizedString(@"Mute", @"")];
    [_muteToggle setState:(hasMute && muted) ? NSOnState : NSOffState];
    [_muteToggle setEnabled:hasMute];
    [_volumeSlider setEnabled:hasVolume];
    if (hasVolume)
        [_volumeSlider setFloatValue:volume];
    [self setNeedsDisplay:YES];
}
@end

@interface ControlCenter () <NSWindowDelegate> {
    ControlCenterPanel *_panel;
    ControlCenterView *_view;
    CGFloat _anchorX;
}
- (void)openAtX:(CGFloat)x;
@end

@implementation ControlCenter

+ (ControlCenter *)shared
{
    static ControlCenter *shared;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        shared = [[ControlCenter alloc] init];
    });
    return shared;
}

- (id)init
{
    if ((self = [super init]) == nil)
        return nil;
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(refresh:) name:PDWiFiChangedNotification object:nil];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(refresh:) name:SoundChangedNotification object:nil];
    return self;
}

- (void)dealloc
{
    [[NSNotificationCenter defaultCenter] removeObserver:self];
    [_panel setDelegate:nil];
    [_panel release];
    [super dealloc];
}

- (BOOL)isOpen
{
    return _panel != nil && [_panel isVisible];
}

- (void)toggleAtX:(CGFloat)x
{
    if ([self isOpen])
        [self close];
    else
        [self openAtX:x];
}

- (void)openAtX:(CGFloat)x
{
    NSScreen *screen = [NSScreen mainScreen];
    NSRect visible = screen ? [screen visibleFrame] : NSMakeRect(0, 0, 1024, 768);
    CGFloat minimumX = NSMinX(visible) + 12;
    CGFloat maximumX = NSMaxX(visible) - CCWidth - 12;
    CGFloat wantedX = x + 20 - CCWidth;
    CGFloat originX = MIN(MAX(wantedX, minimumX), MAX(minimumX, maximumX));
    CGFloat originY = NSMaxY(visible) - CCHeight - 8;
    NSRect frame = NSMakeRect(originX, originY, CCWidth, CCHeight);

    if (_panel == nil) {
        _panel = [[ControlCenterPanel alloc] initWithContentRect:frame
                                                       styleMask:NSBorderlessWindowMask
                                                         backing:NSBackingStoreBuffered
                                                           defer:NO];
        [_panel setOpaque:NO];
        [_panel setBackgroundColor:[NSColor clearColor]];
        [_panel setHasShadow:YES];
        [_panel setLevel:NSModalPanelWindowLevel];
        [_panel setDelegate:self];
        _view = [[ControlCenterView alloc] initWithFrame:NSMakeRect(0, 0, CCWidth, CCHeight) owner:self];
        [_panel setContentView:_view];
        [_view release];
        _view = (ControlCenterView *)[_panel contentView];
    }
    _anchorX = originX;
    [_panel setFrame:frame display:NO];
    [self refresh:nil];
    [_panel makeKeyAndOrderFront:nil];
    [[NSNotificationCenter defaultCenter] postNotificationName:ControlCenterChangedNotification object:self];
}

- (void)close
{
    if (![self isOpen])
        return;
    [_panel orderOut:nil];
    [[NSNotificationCenter defaultCenter] postNotificationName:ControlCenterChangedNotification object:self];
}

- (void)windowDidResignKey:(NSNotification *)note
{
    [self close];
}

- (void)refresh:(NSNotification *)note
{
    if (_view)
        [_view refresh];
}

- (void)toggleWiFi:(id)sender
{
    PDWiFi *wifi = [PDWiFi shared];
    if (wifi.hardware)
        [wifi setPower:!wifi.powered];
    [self refresh:nil];
}

- (void)openWiFiMenu:(id)sender
{
    CGFloat x = _panel ? NSMaxX([_panel frame]) - CCMenuWidth : _anchorX;
    [self close];
    [[WiFiMenu shared] toggleAtX:x];
}

- (void)toggleMute:(id)sender
{
    AudioDeviceID device = ccDefaultOutput();
    UInt32 muted = 0;
    if (ccGetMuted(device, &muted))
        ccSetMuted(device, !muted);
    [self refresh:nil];
}

- (void)setVolume:(id)sender
{
    AudioDeviceID device = ccDefaultOutput();
    Float32 volume = (Float32)[(NSSlider *)sender floatValue];
    ccSetVolume(device, volume);
    if (volume > 0.0f) {
        UInt32 muted = 0;
        if (ccGetMuted(device, &muted) && muted)
            ccSetMuted(device, 0);
    }
    [self refresh:nil];
}

- (void)openSoundMenu:(id)sender
{
    CGFloat x = _panel ? NSMaxX([_panel frame]) - CCMenuWidth : _anchorX;
    [self close];
    [[SoundMenu shared] toggleAtX:x];
}

- (void)openSettings:(id)sender
{
    [self close];
    [[NSWorkspace sharedWorkspace] launchApplication:@"/Applications/Settings.app"];
}
@end
