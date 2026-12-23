#import <AppKit/AppKit.h>
#import <AppKit/NSButton.h>

typedef NS_ENUM(NSInteger, CitronGlassMaterial) {
    CitronGlassMaterialClear = 0,
    CitronGlassMaterialRegular = 1,
    CitronGlassMaterialTinted = 2
};

/* Shared drawing primitive used by native AppKit views that already own hit-testing. */
FOUNDATION_EXPORT void CitronGlassDrawSurface(NSRect rect, BOOL dark, CitronGlassMaterial material,
                                               CGFloat cornerRadius, NSColor *tint, BOOL highlighted);

/* Reusable native CitronOS glass surface. Backdrop blur belongs to the host NSWindow. */
@interface CitronGlassView : NSView {
    CitronGlassMaterial _material;
    CGFloat _cornerRadius;
    NSColor *_tintColor;
}
@property(nonatomic, assign) CitronGlassMaterial material;
@property(nonatomic, assign) CGFloat cornerRadius;
@property(nonatomic, retain) NSColor *tintColor;
@end

/* A real AppKit control: retains native keyboard, focus and accessibility behavior. */
@interface CitronGlassButton : NSButton {
    CitronGlassMaterial _glassMaterial;
    CGFloat _glassCornerRadius;
    NSColor *_glassTintColor;
}
@property(nonatomic, assign) CitronGlassMaterial glassMaterial;
@property(nonatomic, assign) CGFloat glassCornerRadius;
@property(nonatomic, retain) NSColor *glassTintColor;
@end
