import AppKit
import Security
import LocalAuthentication
import CryptoKit
import WebKit
import UniformTypeIdentifiers

final class InkShelf: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler, NSWindowDelegate {
    let process = Process()
    let pipe = Pipe()
    var main: NSWindow!
    var web: WKWebView!
    var endpoint: URL?
    var quitting = false
    // Never pass a library key through a script message, web page or pasteboard.
    private var startupDigest: SHA256.Digest?
    private var keySheet: NSAlert?
    private var keyText: NSTextField?
    private var keyHint: NSTextField?
    private var revealButton: NSButton?
    private var auth: LAContext?
    private var expiry: Timer?
    private var showingKey = false
    private func concealKey(_ hint:String = "查看前请停止录屏和屏幕共享。") {
        expiry?.invalidate()
        expiry=nil
        let old=auth
        auth=nil
        old?.invalidate()
        showingKey=false
        keyText?.stringValue="••••••••  ••••••••  ••••••••  ••••••••"
        keyHint?.stringValue=hint
        revealButton?.title="验证并显示"
        revealButton?.isEnabled=true
    }
    @objc private func protectKey(_ n:Notification) {
        concealKey()
    }
    private func openKeySheet() {
        guard keySheet==nil, main.attachedSheet==nil, NSApp.isActive, process.isRunning else{return}
        let sheet=NSAlert()
        keySheet=sheet
        sheet.messageText="书库密钥"
        sheet.informativeText="这把密钥可解密你的书库。请勿分享或截图。下方按顺序显示 64 位十六进制字符，空格和换行只用于分组。"
        let done=sheet.addButton(withTitle:"关闭")
        done.keyEquivalent="\u{1b}"
        let content=NSView(frame:NSRect(x:0,y:0,width:402,height:116))
        let field=NSTextField(labelWithString:"")
        field.frame=NSRect(x:0,y:57,width:402,height:53)
        field.maximumNumberOfLines=2
        field.lineBreakMode = .byClipping
        field.cell?.usesSingleLineMode=false
        field.cell?.wraps=true
        field.font = .monospacedSystemFont(ofSize:15,weight:.medium)
        field.alignment = .center
        field.isSelectable=false
        field.setAccessibilityElement(false)
        content.addSubview(field)
        keyText=field
        let hint=NSTextField(wrappingLabelWithString:"")
        hint.frame=NSRect(x:0,y:0,width:276,height:47)
        hint.font = .systemFont(ofSize:12)
        hint.textColor = .secondaryLabelColor
        content.addSubview(hint)
        keyHint=hint
        let button=NSButton(title:"验证并显示",target:self,action:#selector(toggleKey))
        button.frame=NSRect(x:280,y:14,width:122,height:34)
        content.addSubview(button)
        revealButton=button
        sheet.accessoryView=content
        sheet.window.sharingType = .none
        concealKey()
        sheet.beginSheetModal(for:main) { [weak self] _ in
            guard let self=self else{return}
            self.concealKey()
            self.keySheet=nil
            self.keyText=nil
            self.keyHint=nil
            self.revealButton=nil
        }
    }
    @objc private func toggleKey() {
        if showingKey {concealKey();return}
        guard auth==nil, NSApp.isActive, let sheet=keySheet, main.attachedSheet === sheet.window else{return}
        let context=LAContext()
        context.localizedCancelTitle="取消"
        guard context.canEvaluatePolicy(.deviceOwnerAuthentication,error:nil) else {
            concealKey("无法进行 Mac 身份验证，请检查系统登录设置。");return
        }
        auth=context
        revealButton?.isEnabled=false
        keyHint?.stringValue="正在验证身份…"
        context.evaluatePolicy(.deviceOwnerAuthentication,localizedReason:"查看墨架的书库加密密钥") { [weak self] ok,_ in
            DispatchQueue.main.async {
                guard let self=self, self.auth === context else{return}
                self.auth=nil
                context.invalidate()
                guard ok else {self.concealKey("验证未完成，密钥已隐藏。");return}
                self.displayVerifiedKey()
            }
        }
    }
    private func displayVerifiedKey() {
        guard let sheet=keySheet, main.attachedSheet === sheet.window, NSApp.isActive,
              process.isRunning, !quitting, var data=libraryKey(create:false) else {
            concealKey("未能读取当前书库密钥，请回到墨架后重试。");return
        }
        defer {data.resetBytes(in:0..<data.count)}
        guard data.count==32, SHA256.hash(data:data)==startupDigest, NSApp.isActive,
              main.attachedSheet === sheet.window else {
            concealKey("无法确认密钥与当前书库匹配，已停止显示。");return
        }
        keyText?.stringValue=Self.groupedKey(data)
        keyHint?.stringValue="30 秒后自动隐藏。请勿分享给任何人。"
        revealButton?.title="立即隐藏"
        showingKey=true
        let timer=Timer(timeInterval:30,repeats:false){[weak self] _ in self?.concealKey("已自动隐藏。再次查看需要重新验证。")}
        expiry=timer
        RunLoop.main.add(timer,forMode:.common)
    }
    static func groupedKey(_ data:Data)->String {
        data.enumerated().map { i,b in
            let sep=i==16 ? "\n" : (i>0 && i%4==0 ? "  " : "")
            return sep+String(format:"%02X",b)
        }.joined()
    }
    @objc private func openPreferences() {
        guard main.attachedSheet==nil else{return}
        web.evaluateJavaScript("window.openPreferences?.()")
    }
    private func libraryKey(create:Bool = true) -> Data? {
        let query: [String:Any] = [kSecClass as String:kSecClassGenericPassword,
            kSecAttrService as String:"org.inkshelf.community.library",
            kSecAttrAccount as String:"InkShelf AES-256 v1",
            kSecAttrSynchronizable as String:false]
        var read=query
        read[kSecReturnData as String]=true
        read[kSecMatchLimit as String]=kSecMatchLimitOne
        var result:CFTypeRef?
        let status=SecItemCopyMatching(read as CFDictionary,&result)
        if status==errSecSuccess, let bytes=result as? Data, bytes.count==32 {return bytes}
        let base=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/InkShelfCommunity")
        guard create, status==errSecItemNotFound, !FileManager.default.fileExists(atPath:base.appendingPathComponent("catalog.ink").path) else{return nil}
        var bytes=Data(count:32)
        guard bytes.withUnsafeMutableBytes({SecRandomCopyBytes(kSecRandomDefault,32,$0.baseAddress!)})==errSecSuccess else{return nil}
        var attrs=query
        attrs[kSecAttrLabel as String]="墨架 · 社区版书库密钥（请勿删除）"
        attrs[kSecValueData as String]=bytes
        guard SecItemAdd(attrs as CFDictionary,nil)==errSecSuccess,
              SecItemCopyMatching(read as CFDictionary,&result)==errSecSuccess,
              let check=result as? Data,check==bytes else{return nil}
        return check
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.add(self, name:"ink")
        web = WKWebView(frame:.zero,configuration:config)
        web.uiDelegate=self
        web.navigationDelegate=self
        main = NSWindow(contentRect:NSMakeRect(0,0,1190,772),styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        main.title="墨架 · Kindle 漫画转换与发送"
        main.minSize=NSSize(width:820,height:580)
        main.contentView=web
        main.delegate=self
        main.center()
        main.setFrameAutosaveName("InkShelfWindow")
        let bar=NSMenu()
        func menu(_ title:String)->NSMenu {
            let item=NSMenuItem();bar.addItem(item)
            let m=NSMenu(title:title);item.submenu=m;return m
        }
        let app=menu("墨架")
        app.addItem(withTitle:"设置…",action:#selector(openPreferences),keyEquivalent:",").target=self
        app.addItem(.separator())
        app.addItem(withTitle:"隐藏墨架",action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:"退出墨架",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let edit=menu("编辑")
        for (name,action,key) in [("撤销","undo:","z"),("剪切","cut:","x"),("复制","copy:","c"),("粘贴","paste:","v"),("全选","selectAll:","a")] {
            edit.addItem(withTitle:name,action:Selector((action)),keyEquivalent:key)
        }
        let shelf=menu("书架")
        shelf.addItem(withTitle:"打开本地漫画…",action:#selector(openLocal),keyEquivalent:"o").target=self
        shelf.addItem(withTitle:"回到普通书架",action:#selector(reset),keyEquivalent:"r").target=self
        shelf.addItem(withTitle:"关闭窗口",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        NSApp.mainMenu=bar
        main.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        message("正在打开书库，请稍候。")
        guard var secret=libraryKey() else {message("无法读取墨架书库密钥。请确认已解锁原 Mac 钥匙串，退出后重试。");return}
        startupDigest=SHA256.hash(data:secret)
        for event in [NSWorkspace.willSleepNotification,NSWorkspace.screensDidSleepNotification,NSWorkspace.sessionDidResignActiveNotification] {
            NSWorkspace.shared.notificationCenter.addObserver(self,selector:#selector(protectKey(_:)),name:event,object:nil)
        }
        let input=Pipe()
        let resources=Bundle.main.resourceURL!
        process.currentDirectoryURL=resources
        let runtime=resources.appendingPathComponent("runtime")
        if FileManager.default.fileExists(atPath:runtime.path) {
            process.executableURL=runtime.appendingPathComponent("bin/python3.12")
        } else {
            process.executableURL=URL(fileURLWithPath:"/opt/homebrew/opt/python@3.12/bin/python3.12")
        }
        process.arguments=["-IBu",resources.appendingPathComponent("server.py").path]
        var env=ProcessInfo.processInfo.environment
        env.removeValue(forKey:"INKSHELF_COMMUNITY_HOME")
        env["SSL_CERT_FILE"]=resources.appendingPathComponent("packages/certifi/cacert.pem").path
        process.environment=env
        process.standardOutput=pipe
        process.standardInput=input
        process.terminationHandler={ _ in DispatchQueue.main.async {
            if !self.quitting { self.message("书库启动失败，请确认没有重复运行、钥匙串可用且磁盘空间充足。请保留原文件并退出后重试。") }
        }}
        do {try process.run()} catch {message("无法启动阅读服务，请重新安装完整应用。自行构建时请检查 Python 3.12。");return}
        input.fileHandleForWriting.write(secret)
        input.fileHandleForWriting.closeFile()
        secret.resetBytes(in:0..<secret.count)
        DispatchQueue.global().async {
            let fd=self.pipe.fileHandleForReading
            var buffer=Data()
            while true {
                let data=fd.availableData
                if data.isEmpty {break}
                buffer.append(data)
                if let i=buffer.firstIndex(of:10) {
                    if let url=URL(string:String(decoding:buffer[..<i],as:UTF8.self)),url.host=="127.0.0.1",url.scheme=="http" {
                        DispatchQueue.main.async { self.endpoint=url;self.web.load(URLRequest(url:url)) }
                    }
                    break
                }
            }
        }
    }
    func message(_ msg:String){
        web.loadHTMLString("<html lang='zh'><meta charset='utf-8'><body style='display:grid;place-items:center;background:#f7f8f4;color:#165744;font:16px -apple-system'><div><h1>墨架</h1>\(msg)</div></body></html>",baseURL:nil)
    }
    let formats:[UTType]=[.pdf,.zip,UTType(filenameExtension:"cbz") ?? .data,UTType(filenameExtension:"epub") ?? .data]
    func windowDidEnterFullScreen(_ n:Notification){web.evaluateJavaScript("window.screenChanged?.(true)")}
    func windowDidExitFullScreen(_ n:Notification){web.evaluateJavaScript("window.screenChanged?.(false)")}
    @objc func openLocal(){
        guard main.attachedSheet==nil else{return}
        let panel=NSOpenPanel();panel.title="直接阅读本地文件";panel.prompt="打开阅读"
        panel.canChooseFiles=true;panel.canChooseDirectories=false;panel.allowedContentTypes=formats
        panel.beginSheetModal(for:main){r in
            if r == .OK,let path=panel.url?.path {
                self.web.callAsyncJavaScript("window.readLocal(path)",arguments:["path":path],in:nil,in:.page,completionHandler:nil)
            }
        }
    }
    @objc func reset(){web.evaluateJavaScript("window.hidePrivate?.()")}
    func applicationDidResignActive(_ n:Notification){if showingKey {concealKey()};if main?.attachedSheet==nil {reset()}}
    func applicationShouldHandleReopen(_ sender:NSApplication, hasVisibleWindows flag:Bool)->Bool { main.makeKeyAndOrderFront(nil); return true }
    func applicationShouldTerminateAfterLastWindowClosed(_ s:NSApplication)->Bool {true}
    func applicationShouldTerminate(_ s:NSApplication)->NSApplication.TerminateReply {
        guard let endpoint=endpoint, process.isRunning else{return .terminateNow}
        var req=URLRequest(url:endpoint.appendingPathComponent("busy"));req.timeoutInterval=2
        URLSession.shared.dataTask(with:req){data,_,_ in
            let busy=data.flatMap{try? JSONSerialization.jsonObject(with:$0) as? [String:Bool]}?["busy"] ?? false
            DispatchQueue.main.async {
                var ok=true
                if busy {
                    let a=NSAlert();a.messageText="仍有制作或发送任务";a.informativeText="现在退出会中断队列。若已开始发送，请先核对邮箱，避免重复发送。"
                    a.addButton(withTitle:"继续运行");a.addButton(withTitle:"退出墨架")
                    ok = a.runModal() == .alertSecondButtonReturn
                    if !ok { self.main.makeKeyAndOrderFront(nil) }
                }
                s.reply(toApplicationShouldTerminate:ok)
            }
        }.resume()
        return .terminateLater
    }
    func applicationWillTerminate(_ notification:Notification) {
        concealKey()
        quitting=true
        if process.isRunning { process.terminate() }
    }
    func webView(_ webView: WKWebView, decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping(WKNavigationActionPolicy)->Void){
        let u=action.request.url
        decisionHandler(u?.scheme=="about" || (endpoint != nil && u==endpoint) ? .allow:.cancel)
    }
    func userContentController(_ c: WKUserContentController,didReceive msg:WKScriptMessage){
        guard let url=endpoint,msg.frameInfo.isMainFrame,msg.frameInfo.request.url==url,
              let d=msg.body as? [String:String],let action=d["action"] else {return}
        if action=="keySheet" {openKeySheet();return}
        if action=="direct"{openLocal();return}
        if action=="fullscreen"{
            let full=main.styleMask.contains(.fullScreen)
            if (d["value"]=="on") != full { main.toggleFullScreen(nil) }
            return
        }
        if action=="choose"{
            let p=NSOpenPanel()
            p.canChooseDirectories=true;p.canChooseFiles=false;p.canCreateDirectories=true
            p.title="选择漫画存储位置";p.prompt="选择文件夹";p.allowsMultipleSelection=false
            p.beginSheetModal(for:main){r in
                if r == .OK, let path=p.url?.path {
                    self.web.callAsyncJavaScript("window.receiveFolder(path)",arguments:["path":path],in:nil,in:.page,completionHandler:nil)
                }
            }
        }else if action=="reveal",let path=d["value"],path.hasPrefix("/"),
                 path.hasSuffix(".epub") || ["original.pdf","original.cbz","original.zip"].contains(URL(fileURLWithPath:path).lastPathComponent){
            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:path)])
        }
    }
    func webView(_ w:WKWebView,runOpenPanelWith p:WKOpenPanelParameters,initiatedByFrame f:WKFrameInfo,completionHandler:@escaping([URL]?)->Void){
        let panel=NSOpenPanel();panel.allowsMultipleSelection=p.allowsMultipleSelection
        panel.canChooseDirectories=p.allowsDirectories;panel.canChooseFiles = !p.allowsDirectories
        if p.allowsDirectories {
            panel.title="选择图片文件夹";panel.prompt="选择文件夹";panel.allowsMultipleSelection=false
        } else {
            panel.allowedContentTypes=formats+["jpg","jpeg","png","webp","gif","bmp","tif","tiff"].compactMap { UTType(filenameExtension:$0) }
        }
        panel.beginSheetModal(for:main){r in completionHandler(r == .OK ? panel.urls:nil)}
    }
    func webView(_ w:WKWebView,runJavaScriptConfirmPanelWithMessage msg:String,initiatedByFrame f:WKFrameInfo,completionHandler:@escaping(Bool)->Void){
        let a=NSAlert();a.messageText="墨架";a.informativeText=msg
        a.addButton(withTitle:"确认");a.addButton(withTitle:"取消")
        a.beginSheetModal(for:main){r in completionHandler(r == .alertFirstButtonReturn)}
    }
}
let app=NSApplication.shared
let applicationDelegate=InkShelf()
app.setActivationPolicy(.regular)
app.delegate=applicationDelegate
app.run()
