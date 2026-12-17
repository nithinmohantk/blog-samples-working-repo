import Foundation

// URLSession uses the operating system's TLS stack (Network.framework), the same one Safari and native apps use.
let host = CommandLine.arguments[1]
let done = DispatchSemaphore(value: 0)
var request = URLRequest(url: URL(string: "https://\(host)/")!)
request.timeoutInterval = 20
print("swift URLSession | macOS \(ProcessInfo.processInfo.operatingSystemVersionString)")
URLSession.shared.dataTask(with: request) { _, response, error in
    if let http = response as? HTTPURLResponse { print("result: http \(http.statusCode)") }
    else { print("result: error \(error?.localizedDescription ?? "unknown")") }
    done.signal()
}.resume()
done.wait()
