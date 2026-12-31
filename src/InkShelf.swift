import AppKit
import Security
import WebKit
import UniformTypeIdentifiers

final class InkShelf: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler, NSWindowDelegate {
    let process = Process()
    let pipe = Pipe()
    var main: NSWindow!
    var web: WKWebView!
    var endpoint: URL?
    var quitting = false
    private func libraryKey() -> Data? {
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
        guard status==errSecItemNotFound, !FileManager.default.fileExists(atPath:base.appendingPathComponent("catalog.ink").path) else{return nil}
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
        main.title="墨架 · InkShelf 社区版"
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
        app.addItem(withTitle:"隐藏墨架",action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:"退出墨架",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let edit=menu("编辑")
        for (name,action,key) in [("撤销","undo:","z"),("剪切","cut:","x"),("复制","copy:","c"),("粘贴","paste:","v"),("全选","selectAll:","a")] {
            edit.addItem(withTitle:name,action:Selector((action)),keyEquivalent:key)
        }
        let shelf=menu("书架")
        shelf.addItem(withTitle:"打开本地漫画…",action:#selector(openLocal),keyEquivalent:"o").target=self
        shelf.addItem(withTitle:"回到 普通书架",action:#selector(reset),keyEquivalent:"r").target=self
        shelf.addItem(withTitle:"关闭窗口",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        NSApp.mainMenu=bar
        main.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        message("正在打开书库，请稍候。")
        guard var secret=libraryKey() else {message("无法读取墨架书库密钥。请确认已解锁原 Mac 钥匙串，退出后重试。");return}
        let input=Pipe()
        let resources=Bundle.main.resourceURL!
        process.currentDirectoryURL=resources
        process.executableURL=URL(fileURLWithPath:"/opt/homebrew/opt/python@3.12/bin/python3.12")
        process.arguments=["-IBu",resources.appendingPathComponent("server.py").path]
        var env=ProcessInfo.processInfo.environment
        env.removeValue(forKey:"INKSHELF_COMMUNITY_HOME")
        process.environment=env
        process.standardOutput=pipe
        process.standardInput=input
        process.terminationHandler={ _ in DispatchQueue.main.async {
            if !self.quitting { self.message("书库启动失败，请确认没有重复运行、钥匙串可用且磁盘空间充足。请保留原文件并退出后重试。") }
        }}
        do {try process.run()} catch {message("无法启动本机 Python 3.12，请检查 Homebrew 安装。");return}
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
    func applicationDidResignActive(_ n:Notification){if main?.attachedSheet==nil {reset()}}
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
        }else if action=="reveal",let path=d["value"],path.hasSuffix(".epub"){
            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:path)])
        }
    }
    func webView(_ w:WKWebView,runOpenPanelWith p:WKOpenPanelParameters,initiatedByFrame f:WKFrameInfo,completionHandler:@escaping([URL]?)->Void){
        let panel=NSOpenPanel();panel.allowsMultipleSelection=p.allowsMultipleSelection
        panel.canChooseDirectories=false;panel.canChooseFiles=true
        panel.allowedContentTypes=formats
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
