#import <AppKit/AppKit.h>

typedef NS_ENUM(NSInteger, CitronGlassMaterial) {
    CitronGlassMaterialClear = 0,
    CitronGlassMaterialRegular = 1,
    CitronGlassMaterialTinted = 2
};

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
