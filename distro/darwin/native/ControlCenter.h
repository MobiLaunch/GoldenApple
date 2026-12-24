#import <AppKit/AppKit.h>

extern NSString *const ControlCenterChangedNotification;

@interface ControlCenter : NSObject
+ (ControlCenter *)shared;
- (void)toggleAtX:(CGFloat)x;
- (BOOL)isOpen;
- (void)close;
@end
