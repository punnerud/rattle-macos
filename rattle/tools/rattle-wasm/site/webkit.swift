// SPDX-License-Identifier: Apache-2.0
// The WebKit of this Mac, for test.mjs: a WKWebView without a visible window, driven by JSON lines.
// {"do":"open","url":..,"width":..,"dark":..} | {"do":"eval","js":..} | {"do":"shot","path":..}
import AppKit
import WebKit

final class Driver: NSObject, WKNavigationDelegate {
    var window: NSWindow!
    var view: WKWebView!
    var loaded: (() -> Void)?

    func answer(_ value: [String: Any]) {
        let data = try! JSONSerialization.data(withJSONObject: value)
        print(String(data: data, encoding: .utf8)!)
        fflush(stdout)
    }

    func open(_ url: String, _ width: Double, _ dark: Bool) {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        let watch = """
            window.__errors = [];
            const keep = (text) => window.__errors.push(String(text));
            const error = console.error;
            console.error = (...words) => { keep(words.join(' ')); error(...words); };
            addEventListener('error', (e) => keep(e.message || 'a file did not load'), true);
            addEventListener('unhandledrejection', (e) => keep(e.reason));
            addEventListener('securitypolicyviolation', (e) => keep('blocked: ' + e.blockedURI));
            """
        configuration.userContentController.addUserScript(
            WKUserScript(source: watch, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        let frame = NSRect(x: 0, y: 0, width: width, height: 900)
        view = WKWebView(frame: frame, configuration: configuration)
        view.navigationDelegate = self
        window = NSWindow(contentRect: frame, styleMask: [.borderless], backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
        window.contentView = view
        loaded = { self.answer(["ok": true]) }
        view.load(URLRequest(url: URL(string: url)!))
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        loaded?()
        loaded = nil
    }

    func handle(_ request: [String: Any]) {
        switch request["do"] as! String {
        case "open":
            open(request["url"] as! String, request["width"] as! Double, request["dark"] as! Bool)
        case "eval":
            let body = "return JSON.stringify(await (\(request["js"] as! String)))"
            view.callAsyncJavaScript(body, arguments: [:], in: nil, in: .page) { result in
                switch result {
                case .success(let value): self.answer(["value": value as? String ?? "null"])
                case .failure(let error): self.answer(["error": "\(error)"])
                }
            }
        case "shot":
            view.evaluateJavaScript("document.documentElement.scrollHeight") { height, _ in
                let size = NSSize(width: self.view.frame.width, height: CGFloat((height as! NSNumber).doubleValue))
                self.window.setContentSize(size)
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                    self.view.takeSnapshot(with: nil) { image, _ in
                        let bitmap = NSBitmapImageRep(data: image!.tiffRepresentation!)!
                        let png = bitmap.representation(using: .png, properties: [:])!
                        try! png.write(to: URL(fileURLWithPath: request["path"] as! String))
                        self.answer(["ok": true])
                    }
                }
            }
        default:
            exit(0)
        }
    }
}

let application = NSApplication.shared
application.setActivationPolicy(.prohibited)
let driver = Driver()
DispatchQueue.global().async {
    while let line = readLine() {
        let request = try! JSONSerialization.jsonObject(with: Data(line.utf8)) as! [String: Any]
        DispatchQueue.main.async { driver.handle(request) }
    }
    exit(0)
}
application.run()
