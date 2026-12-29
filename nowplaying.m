// Prints what the Mac is playing as one line of JSON, cover included.
// macOS only answers Apple's own programs, so this is a library that /usr/bin/perl loads (see nowplaying.py).
#import <Foundation/Foundation.h>
#include <dlfcn.h>

typedef void (*GetInfo)(dispatch_queue_t, void (^)(NSDictionary *));

__attribute__((visibility("default"))) void now_playing(void) {
    @autoreleasepool {
        void *mr = dlopen("/System/Library/PrivateFrameworks/MediaRemote.framework/MediaRemote", RTLD_LAZY);
        GetInfo get = mr ? (GetInfo)dlsym(mr, "MRMediaRemoteGetNowPlayingInfo") : NULL;
        if (!get) exit(1);
        __block NSDictionary *info = nil;
        dispatch_semaphore_t done = dispatch_semaphore_create(0);
        get(dispatch_get_global_queue(0, 0), ^(NSDictionary *d) { info = [d copy]; dispatch_semaphore_signal(done); });
        if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 3 * NSEC_PER_SEC))) exit(1);
        NSMutableDictionary *out = [NSMutableDictionary dictionary];
        for (NSString *k in @[@"Title", @"Artist", @"Album", @"PlaybackRate", @"ArtworkMIMEType"]) {
            id v = info[[@"kMRMediaRemoteNowPlayingInfo" stringByAppendingString:k]];
            if ([v isKindOfClass:NSString.class] || [v isKindOfClass:NSNumber.class]) out[k] = v;
        }
        NSData *art = info[@"kMRMediaRemoteNowPlayingInfoArtworkData"];
        if ([art isKindOfClass:NSData.class]) out[@"Artwork"] = [art base64EncodedStringWithOptions:0];
        NSData *json = [NSJSONSerialization dataWithJSONObject:out options:0 error:nil];
        fwrite(json.bytes, 1, json.length, stdout);
        fflush(stdout);
        exit(0);
    }
}
