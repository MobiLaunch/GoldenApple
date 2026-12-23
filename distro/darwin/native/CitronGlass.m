#import "CitronGlass.h"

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
    NSRect bounds = NSInsetRect([self bounds], 0.5, 0.5);
    CGFloat radius = MIN(_cornerRadius, MIN(NSWidth(bounds), NSHeight(bounds)) * 0.5);
    NSBezierPath *shape = [NSBezierPath bezierPathWithRoundedRect:bounds xRadius:radius yRadius:radius];
    NSColor *base;
    if (_material == CitronGlassMaterialRegular)
        base = dark ? [NSColor colorWithCalibratedRed:0.10 green:0.15 blue:0.17 alpha:0.78] : [NSColor colorWithCalibratedRed:0.94 green:0.97 blue:0.92 alpha:0.78];
    else if (_material == CitronGlassMaterialTinted)
        base = dark ? [NSColor colorWithCalibratedRed:0.09 green:0.18 blue:0.18 alpha:0.82] : [NSColor colorWithCalibratedRed:0.89 green:0.96 blue:0.86 alpha:0.82];
    else
        base = dark ? [NSColor colorWithCalibratedRed:0.055 green:0.085 blue:0.11 alpha:0.60] : [NSColor colorWithCalibratedRed:0.96 green:0.985 blue:0.95 alpha:0.58];
    [NSGraphicsContext saveGraphicsState];
    [shape addClip];
    [base setFill];
    NSRectFill(bounds);
    NSGradient *sheen = [[[NSGradient alloc] initWithStartingColor:[NSColor colorWithCalibratedWhite:1 alpha:dark ? 0.13 : 0.34] endingColor:[NSColor colorWithCalibratedWhite:1 alpha:0.0]] autorelease];
    [sheen drawInBezierPath:shape angle:270.0];
    if (_tintColor != nil) { [_tintColor setFill]; NSRectFillUsingOperation(bounds, NSCompositeSourceAtop); }
    [(dark ? [NSColor colorWithCalibratedWhite:1 alpha:0.24] : [NSColor colorWithCalibratedWhite:1 alpha:0.78]) setStroke];
    [shape setLineWidth:1.0];
    [shape stroke];
    NSBezierPath *inner = [NSBezierPath bezierPathWithRoundedRect:NSInsetRect(bounds, 1.0, 1.0) xRadius:MAX(0.0, radius - 1.0) yRadius:MAX(0.0, radius - 1.0)];
    [(dark ? [NSColor colorWithCalibratedWhite:0 alpha:0.16] : [NSColor colorWithCalibratedWhite:0 alpha:0.08]) setStroke];
    [inner setLineWidth:0.5];
    [inner stroke];
    [NSGraphicsContext restoreGraphicsState];
}
@end
