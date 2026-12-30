#import <Foundation/Foundation.h>
#import <Virtualization/Virtualization.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        void (^completion)(VZMacOSRestoreImage *, NSError *) = ^(VZMacOSRestoreImage *image, NSError *error) {
            if (error || !image.mostFeaturefulSupportedConfiguration) {
                fprintf(stderr, "description=%s\nreason=%s\nkeys=%s\n", error.localizedDescription.UTF8String ?: "", error.localizedFailureReason.UTF8String ?: "", error.userInfo.allKeys.description.UTF8String ?: "");
                NSMutableArray *chain = [NSMutableArray array]; NSError *current = error; for (int i=0; current && i<4; i++) { NSString *message = current.localizedDescription.lowercaseString; [chain addObject:@{@"domain": current.domain, @"code": @(current.code), @"mentionsEntitlement": @([message containsString:@"entitlement"]), @"mentionsNetwork": @([message containsString:@"network"] || [message containsString:@"internet"]), @"mentionsUnsupported": @([message containsString:@"unsupported"] || [message containsString:@"not supported"])}]; current = current.userInfo[NSUnderlyingErrorKey]; } NSDictionary *value = @{ @"errorDomain": error.domain ?: @"NoCompatibleGuestConfiguration", @"errorCode": @(error.code), @"errorChain": chain, @"VMCreated": @NO, @"imageDownloaded": @NO };
                NSData *data = [NSJSONSerialization dataWithJSONObject:value options:0 error:nil];
                puts([[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding].UTF8String);
                exit(1);
            }
            NSOperatingSystemVersion version = image.operatingSystemVersion;
            VZMacOSConfigurationRequirements *config = image.mostFeaturefulSupportedConfiguration;
            NSDictionary *value = @{
                @"source": argc == 2 ? @"Apple VZMacOSRestoreImage.loadFileURL" : @"Apple VZMacOSRestoreImage.fetchLatestSupported",
                @"downloadURL": image.URL.absoluteString,
                @"OS": [NSString stringWithFormat:@"%ld.%ld.%ld", version.majorVersion, version.minorVersion, version.patchVersion],
                @"build": image.buildVersion,
                @"minimumCPUCount": @(config.minimumSupportedCPUCount),
                @"minimumMemoryBytes": @(config.minimumSupportedMemorySize),
                @"hardwareModelSupported": @(config.hardwareModel.supported),
                @"restoreImageSupported": @(image.supported),
                @"VMCreated": @NO,
                @"imageDownloaded": @(argc == 2)
            };
            NSData *data = [NSJSONSerialization dataWithJSONObject:value options:0 error:nil];
            puts([[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding].UTF8String);
            exit(0);
        };
        if (argc == 2) {
            [VZMacOSRestoreImage loadFileURL:[NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]] completionHandler:completion];
        } else {
            [VZMacOSRestoreImage fetchLatestSupportedWithCompletionHandler:completion];
        }
        [[NSRunLoop mainRunLoop] run];
    }
    return 1;
}
