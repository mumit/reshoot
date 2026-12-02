import AppKit
import WebKit

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKDownloadDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var engine: Process?
    var log = Data()
    var outputData = Data()
    var origin: URL?
    var quitting = false
    var replied = false
    var input: Pipe?
    var opened = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        let item = NSMenuItem(); menu.addItem(item)
        let actions = NSMenu(); item.submenu = actions
        actions.addItem(withTitle: "Open project…", action: #selector(openProject), keyEquivalent: "o").target = self
        actions.addItem(withTitle: "Try notes example…", action: #selector(tryNotes), keyEquivalent: "n").target = self
        actions.addItem(NSMenuItem.separator())
        actions.addItem(withTitle: "Quit Reshoot", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        NSApp.mainMenu = menu
        let editItem = NSMenuItem(); menu.addItem(editItem)
        let edit = NSMenu(title: "Edit"); editItem.submenu = edit
        for (title, selector, key) in [("Undo", "undo:", "z"), ("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select all", "selectAll:", "a")] {
            edit.addItem(withTitle: title, action: Selector(selector), keyEquivalent: key)
        }
        web = WKWebView(frame: .zero); web.navigationDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 880), styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "Reshoot prototype"; window.contentView = web; window.center(); window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        let args = CommandLine.arguments
        if let index = args.firstIndex(of: "--project"), index + 1 < args.count { start(URL(fileURLWithPath: args[index + 1]), notes: false); return }
        if let path = UserDefaults.standard.string(forKey: "lastProject"), FileManager.default.fileExists(atPath: path) { start(URL(fileURLWithPath: path), notes: false); return }
        let alert = NSAlert(); alert.messageText = "Make a repeatable demo"; alert.informativeText = "Open a reshoot project or try the made-up notes app."
        alert.addButton(withTitle: "Try notes example"); alert.addButton(withTitle: "Open project"); alert.addButton(withTitle: "Quit")
        let response = alert.runModal()
        if response == .alertFirstButtonReturn { tryNotes() }
        else if response == .alertSecondButtonReturn { openProject() }
        else { NSApp.terminate(nil) }
    }
    @objc func openProject() {
        guard engine == nil else { message("Open one project per session", "Quit and reopen to switch projects. Saved fields stay in the project."); return }
        let panel = NSOpenPanel(); panel.canChooseDirectories = true; panel.canChooseFiles = true; panel.allowsMultipleSelection = false
        panel.message = "Choose a demo folder or reshoot.toml"
        if panel.runModal() == .OK, let url = panel.url { start(url, notes: false) }
    }
    @objc func tryNotes() {
        guard engine == nil else { message("A project is already open", "Quit and reopen to try another project."); return }
        let panel = NSSavePanel(); panel.nameFieldStringValue = "Reshoot notes"; panel.message = "Choose a new folder for the synthetic notes project"
        if panel.runModal() == .OK, let url = panel.url { start(url, notes: true) }
    }
    func message(_ title: String, _ text: String) {
        let alert = NSAlert(); alert.messageText = title; alert.informativeText = text; alert.runModal()
    }
    func start(_ project: URL, notes: Bool) {
        guard let resources = Bundle.main.resourceURL else { return }
        let process = Process(); let output = Pipe(); let errors = Pipe()
        process.executableURL = resources.appendingPathComponent("python/bin/python3")
        process.arguments = ["-m", "reshoot.desktop", "--exit-with-stdin", notes ? "--notes" : "--project", project.path]
        var env = ProcessInfo.processInfo.environment
        env["PYTHONHOME"] = resources.appendingPathComponent("python").path
        env["PYTHONPATH"] = resources.appendingPathComponent("site").path
        env["PATH"] = resources.appendingPathComponent("bin").path + ":" + resources.appendingPathComponent("python/bin").path + ":/usr/bin:/bin"
        let metadata = try? Data(contentsOf: resources.appendingPathComponent("build.json"))
        let build = metadata.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
        guard let browser = build?["browser_executable"] as? String else { message("Missing bundled browser", "Build the complete prototype before opening it."); return }
        env["RESHOOT_CHROME"] = resources.appendingPathComponent(browser).path
        env["RESHOOT_NO_GIT"] = "1"; env["PYTHONUNBUFFERED"] = "1"
        // The engine stops when this pipe closes, which also happens if the app crashes or is force-quit.
        let input = Pipe(); self.input = input
        process.environment = env; process.standardInput = input; process.standardOutput = output; process.standardError = errors
        errors.fileHandleForReading.readabilityHandler = { handle in
            let bytes = handle.availableData
            DispatchQueue.main.async { self.log.append(bytes); if self.log.count > 12000 { self.log = self.log.suffix(12000) } }
        }
        output.fileHandleForReading.readabilityHandler = { handle in
            let bytes = handle.availableData
            DispatchQueue.main.async {
                self.outputData.append(bytes)
                guard let end = self.outputData.firstIndex(of: 10) else { return }
                let line = self.outputData.prefix(upTo: end); self.outputData.removeSubrange(...end)
                guard let object = try? JSONSerialization.jsonObject(with: line) as? [String: Any], let text = object["url"] as? String, let url = URL(string: text) else { return }
                self.origin = url; self.opened = true
                self.web.load(URLRequest(url: url)); self.window.title = "Reshoot · " + project.lastPathComponent
                UserDefaults.standard.set(project.path, forKey: "lastProject")
            }
        }
        process.terminationHandler = { _ in DispatchQueue.main.async {
            output.fileHandleForReading.readabilityHandler = nil; errors.fileHandleForReading.readabilityHandler = nil; self.engine = nil
            if self.quitting { self.finishQuitting() }
            else { self.message("Studio stopped", String(data: self.log, encoding: .utf8) ?? "Reopen the project to continue.") }
        } }
        do { try process.run(); engine = process }
        catch { message("Could not start the bundled engine", error.localizedDescription) }
    }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let process = engine, process.isRunning else { return .terminateNow }
        quitting = true; process.interrupt()
        // The engine waits up to 30 s for a job to stop. Past that, quit anyway: closing its input stops it too.
        DispatchQueue.main.asyncAfter(deadline: .now() + 45) { self.finishQuitting() }
        return .terminateLater
    }
    func finishQuitting() {
        guard !replied else { return }
        replied = true; NSApp.reply(toApplicationShouldTerminate: true)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = navigationAction.request.url else { decisionHandler(.cancel); return }
        if navigationAction.targetFrame == nil { decisionHandler(.cancel); NSWorkspace.shared.open(url); return }
        if let base = origin, url.scheme == base.scheme && url.host == base.host && url.port == base.port && url.path.hasPrefix(base.path) {
            decisionHandler(navigationAction.shouldPerformDownload ? .download : .allow)
        } else { decisionHandler(.cancel); if navigationAction.navigationType == .linkActivated { NSWorkspace.shared.open(url) } }
    }
    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(navigationResponse.canShowMIMEType ? .allow : .download)
    }
    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel(); panel.nameFieldStringValue = suggestedFilename
        completionHandler(panel.runModal() == .OK ? panel.url : nil)
    }
}
let app = NSApplication.shared
let delegate = App(); app.delegate = delegate; app.setActivationPolicy(.regular); app.run()
