#import "CitronGlass.h"

static void CitronGlassDrawSurface(NSRect rect, BOOL dark, CitronGlassMaterial material,
                                   CGFloat cornerRadius, NSColor *tint, BOOL highlighted)
{
    NSRect bounds = NSInsetRect(rect, 0.5, 0.5);
    CGFloat radius = MIN(cornerRadius, MIN(NSWidth(bounds), NSHeight(bounds)) * 0.5);
    NSBezierPath *shape = [NSBezierPath bezierPathWithRoundedRect:bounds xRadius:radius yRadius:radius];
    CGFloat pressedAlpha = highlighted ? 0.12 : 0.0;
    NSColor *base;
    if (material == CitronGlassMaterialRegular)
        base = dark ? [NSColor colorWithCalibratedRed:0.10 green:0.15 blue:0.17 alpha:0.78 + pressedAlpha] : [NSColor colorWithCalibratedRed:0.94 green:0.97 blue:0.92 alpha:0.78 + pressedAlpha];
    else if (material == CitronGlassMaterialTinted)
        base = dark ? [NSColor colorWithCalibratedRed:0.09 green:0.18 blue:0.18 alpha:0.82 + pressedAlpha] : [NSColor colorWithCalibratedRed:0.89 green:0.96 blue:0.86 alpha:0.82 + pressedAlpha];
    else
        base = dark ? [NSColor colorWithCalibratedRed:0.055 green:0.085 blue:0.11 alpha:0.60 + pressedAlpha] : [NSColor colorWithCalibratedRed:0.96 green:0.985 blue:0.95 alpha:0.58 + pressedAlpha];
    [NSGraphicsContext saveGraphicsState];
    [shape addClip];
    [base setFill];
    NSRectFill(bounds);
    NSGradient *sheen = [[[NSGradient alloc] initWithStartingColor:[NSColor colorWithCalibratedWhite:1 alpha:(dark ? 0.13 : 0.34) + (highlighted ? 0.10 : 0.0)] endingColor:[NSColor colorWithCalibratedWhite:1 alpha:0.0]] autorelease];
    [sheen drawInBezierPath:shape angle:270.0];
    if (tint != nil) { [tint setFill]; NSRectFillUsingOperation(bounds, NSCompositeSourceAtop); }
    [(dark ? [NSColor colorWithCalibratedWhite:1 alpha:0.24] : [NSColor colorWithCalibratedWhite:1 alpha:0.78]) setStroke];
    [shape setLineWidth:1.0];
    [shape stroke];
    NSBezierPath *inner = [NSBezierPath bezierPathWithRoundedRect:NSInsetRect(bounds, 1.0, 1.0) xRadius:MAX(0.0, radius - 1.0) yRadius:MAX(0.0, radius - 1.0)];
    [(dark ? [NSColor colorWithCalibratedWhite:0 alpha:0.16] : [NSColor colorWithCalibratedWhite:0 alpha:0.08]) setStroke];
    [inner setLineWidth:0.5];
    [inner stroke];
    [NSGraphicsContext restoreGraphicsState];
}

@implementation CitronGlassButton
@synthesize glassMaterial = _glassMaterial;
@synthesize glassCornerRadius = _glassCornerRadius;
@synthesize glassTintColor = _glassTintColor;

- (instancetype)initWithFrame:(NSRect)frame
{
    if ((self = [super initWithFrame:frame]) != nil) {
        _glassMaterial = CitronGlassMaterialRegular;
        _glassCornerRadius = 12.0;
        [self setTransparent:YES];
        [self setBordered:NO];
        [self setBezeled:NO];
        [self setFocusRingType:NSFocusRingTypeExterior];
    }
    return self;
}
- (void)dealloc { [_glassTintColor release]; [super dealloc]; }
- (void)setGlassMaterial:(CitronGlassMaterial)value { _glassMaterial = value; [self setNeedsDisplay:YES]; }
- (void)setGlassCornerRadius:(CGFloat)value { _glassCornerRadius = MAX(0.0, value); [self setNeedsDisplay:YES]; }
- (void)setGlassTintColor:(NSColor *)value { if (_glassTintColor == value) return; [value retain]; [_glassTintColor release]; _glassTintColor = value; [self setNeedsDisplay:YES]; }
- (void)drawRect:(NSRect)dirty
{
    BOOL dark = [[self effectiveAppearance] _isDark];
    BOOL highlighted = [[self cell] isHighlighted] || [[self cell] state] == NSOnState;
    CitronGlassDrawSurface([self bounds], dark, _glassMaterial, _glassCornerRadius, _glassTintColor, highlighted);
    [super drawRect:dirty];
}
@end


@implementation CitronGlassView
@synthesize material = _material;
@synthesize cornerRadius = _cornerRadius;
@synthesize tintColor = _tintColor;

- (instancetype)initWithFrame:(NSRect)frame
{
    if ((self = [super initWithFrame:frame]) != nil) {
        _material = CitronGlassMaterialClear;
        _cornerRadius = 22.0;
    }
    return self;
}
- (void)dealloc { [_tintColor release]; [super dealloc]; }
- (void)setMaterial:(CitronGlassMaterial)value { if (_material != value) { _material = value; [self setNeedsDisplay:YES]; } }
- (void)setCornerRadius:(CGFloat)value { _cornerRadius = MAX(0.0, value); [self setNeedsDisplay:YES]; }
- (void)setTintColor:(NSColor *)value { if (_tintColor == value) return; [value retain]; [_tintColor release]; _tintColor = value; [self setNeedsDisplay:YES]; }
- (BOOL)isOpaque { return NO; }

- (void)drawRect:(NSRect)dirty
{
    BOOL dark = [[self effectiveAppearance] _isDark];
    CitronGlassDrawSurface([self bounds], dark, _material, _cornerRadius, _tintColor, NO);
}
@end
