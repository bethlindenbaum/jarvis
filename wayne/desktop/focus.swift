// Session-only references. No window titles, global keystrokes or arbitrary menu actions.
import AppKit
import ApplicationServices

typealias Row = [String: Any]
let workspace = NSWorkspace.shared

func attribute(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, key as CFString, &result) == .success
        else { return nil }
    return result
}

func focused(_ root: AXUIElement) -> AXUIElement? {
    guard let value = attribute(root, kAXFocusedWindowAttribute),
          CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
    return (value as! AXUIElement)
}

func windows(_ root: AXUIElement) -> [AXUIElement]? {
    return attribute(root, kAXWindowsAttribute) as? [AXUIElement]
}

func readFrame(_ item: AXUIElement) -> CGRect? {
    var point = CGPoint.zero
    var size = CGSize.zero
    guard let p = attribute(item, kAXPositionAttribute), CFGetTypeID(p) == AXValueGetTypeID(),
          let s = attribute(item, kAXSizeAttribute), CFGetTypeID(s) == AXValueGetTypeID(),
          AXValueGetValue(p as! AXValue, .cgPoint, &point),
          AXValueGetValue(s as! AXValue, .cgSize, &size) else { return nil }
    return CGRect(origin:point, size:size)
}

func geometry(_ item: AXUIElement) -> String {
    readFrame(item).map(describeFrame) ?? "unknown position"
}

func describeFrame(_ frame: CGRect) -> String {
    let point = frame.origin, size = frame.size
    return "\(Int(size.width)) × \(Int(size.height)) at (\(Int(point.x)), \(Int(point.y)))"
}

struct Target {
    let app: NSRunningApplication
    let window: AXUIElement?
    var root: AXUIElement { AXUIElementCreateApplication(app.processIdentifier) }
    var name: String { app.localizedName ?? "Unknown" }
    var valid: Bool {
        guard !app.isTerminated, app.activationPolicy == .regular,
              let current = NSRunningApplication(processIdentifier: app.processIdentifier),
              current == app else { return false }
        guard let w = window else { return true }
        return AXIsProcessTrusted() && windows(root)?.contains(where: { CFEqual($0, w) }) == true
    }
    var minimized: Bool? {
        guard let w = window else { return false }
        return attribute(w, kAXMinimizedAttribute) as? Bool
    }
    var selected: Bool {
        guard workspace.frontmostApplication == app else { return false }
        guard let w = window else { return true }
        guard let f = focused(root) else { return false }
        return minimized == false && CFEqual(w, f)
    }
    func describe() -> Row {
        return ["name": name, "specific": window != nil, "geometry": window.map(geometry) ?? "",
                "minimized": minimized as Any]
    }
}

func currentTarget() -> Target? {
    guard let app = workspace.frontmostApplication, app.activationPolicy == .regular else { return nil }
    let root = AXUIElementCreateApplication(app.processIdentifier)
    return Target(app: app, window: AXIsProcessTrusted() ? focused(root) : nil)
}

// Only these reviewed app/menu combinations may create windows.
let supported = [
    "Safari": ("com.apple.Safari", "/System/Cryptexes/App/System/Applications/Safari.app", "New Window"),
    "TextEdit": ("com.apple.TextEdit", "/System/Applications/TextEdit.app", "New"),
    "Calculator": ("com.apple.calculator", "/System/Applications/Calculator.app", "")
]

func verifiedApp(_ name: String) -> NSRunningApplication? {
    guard let (bundle, path, _) = supported[name] else { return nil }
    let matches = NSRunningApplication.runningApplications(withBundleIdentifier: bundle)
    guard matches.count == 1, let app = matches.first, app.isFinishedLaunching,
          !app.isTerminated, app.activationPolicy == .regular,
          app.bundleURL?.resolvingSymlinksInPath().path ==
          URL(fileURLWithPath: path).resolvingSymlinksInPath().path else { return nil }
    return app
}

// TextEdit can report AXDialog while a standard window is in the Dock.
func listedWindow(_ w: AXUIElement) -> Bool {
    let role = attribute(w, kAXSubroleAttribute) as? String
    return role == kAXStandardWindowSubrole ||
        (role == kAXDialogSubrole && attribute(w, kAXMinimizedAttribute) as? Bool == true)
}

func standard(_ root: AXUIElement) -> [AXUIElement]? {
    guard let all = windows(root) else { return nil }
    var result = [AXUIElement]()
    for item in all {
        guard let role = attribute(item, kAXSubroleAttribute) as? String else { return nil }
        if listedWindow(item) { result.append(item); continue }
        if role == kAXDialogSubrole || role == kAXSystemDialogSubrole { return nil }
    }
    return result
}

func children(_ item: AXUIElement) -> [AXUIElement] {
    attribute(item, kAXChildrenAttribute) as? [AXUIElement] ?? []
}

func newMenu(_ root: AXUIElement, _ title: String) -> AXUIElement? {
    guard !title.isEmpty, let bar = attribute(root, kAXMenuBarAttribute),
          CFGetTypeID(bar) == AXUIElementGetTypeID() else { return nil }
    for header in children(bar as! AXUIElement)
        where attribute(header, kAXTitleAttribute) as? String == "File" {
        for menu in children(header) {
            for item in children(menu) where
                attribute(item, kAXMenuItemCmdCharAttribute) as? String == "N" &&
                attribute(item, kAXMenuItemCmdModifiersAttribute) as? Int == 0 &&
                attribute(item, kAXTitleAttribute) as? String == title &&
                attribute(item, kAXEnabledAttribute) as? Bool == true {
                return item
            }
        }
    }
    return nil
}

struct Creation {
    let name: String
    let app: NSRunningApplication
    let originals: [AXUIElement]
    let deadline = ProcessInfo.processInfo.systemUptime + 60

    func preserved(_ current: [AXUIElement]) -> Bool {
        originals.allSatisfy { old in current.contains { CFEqual(old, $0) } }
    }

    func perform() -> Row {
        guard ProcessInfo.processInfo.systemUptime < deadline, AXIsProcessTrusted(),
              verifiedApp(name) == app, let (_, _, title) = supported[name] else {
            return ["status":"changed"]
        }
        let root = AXUIElementCreateApplication(app.processIdentifier)
        guard let current = standard(root), current.count == originals.count,
              preserved(current) else { return ["status":"changed"] }
        let old = currentTarget()
        if workspace.frontmostApplication != app {
            _ = app.activate(options: [])
            for _ in 0..<20 {
                RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.06))
                if workspace.frontmostApplication == app { break }
            }
        }
        guard workspace.frontmostApplication == app, let latest = standard(root),
              latest.count == originals.count, preserved(latest), let menu = newMenu(root, title)
            else { return ["status":"changed"] }
        guard AXUIElementPerformAction(menu, kAXPressAction as CFString) == .success else {
            return ["status":"unverified"]
        }
        for _ in 0..<40 {
            RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.1))
            guard !app.isTerminated else { break }
            if let now = standard(root), now.count == originals.count + 1, preserved(now),
               let added = now.first(where: { item in !originals.contains { CFEqual($0, item) } }),
               Target(app: app, window: added).selected {
                previous = old
                return ["status":"created", "count":now.count]
            }
        }
        return ["status":"unverified"]
    }
}

var creation: Creation?

var choices = [Int: Target]()
var serial = Int(CommandLine.arguments.dropFirst().first ?? "0") ?? 0
var previous: Target?
var pending: (Target, Bool, TimeInterval)?
struct Display: Equatable {
    let id: CGDirectDisplayID
    let builtin: Bool
    let area: CGRect
}

func displays() -> [Display] {
    let screens = NSScreen.screens
    guard let top = screens.first?.frame.maxY else { return [] }
    return screens.compactMap { screen in
        guard let n = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else { return nil }
        let r = screen.visibleFrame
        return Display(id: n.uint32Value, builtin: CGDisplayIsBuiltin(n.uint32Value) != 0,
                       area: CGRect(x:r.minX, y:top-r.maxY, width:r.width, height:r.height))
    }
}

func destination(_ screens: [Display], _ frame: CGRect, _ requested: String) -> Display? {
    if requested == "other" || requested == "current" {
        guard requested != "other" || screens.count == 2 else { return nil }
        let areas = screens.map { screen -> CGFloat in
            let r = screen.area.intersection(frame)
            return r.isEmpty ? 0 : r.width * r.height
        }
        guard let best = areas.max(), best > 0, areas.filter({ $0 == best }).count == 1,
              let index = areas.firstIndex(of: best) else { return nil }
        return screens[requested == "other" ? 1-index : index]
    }
    let matches = screens.filter { ($0.builtin ? "macbook" : "external") == requested }
    return matches.count == 1 ? matches.first : nil
}

func placement(_ frame: CGRect, _ area: CGRect, _ mode: String) -> CGRect? {
    let half = floor(area.width / 2)
    switch mode {
    case "left": return CGRect(x:area.minX, y:area.minY, width:half, height:area.height)
    case "right": return CGRect(x:area.minX+half, y:area.minY, width:area.width-half, height:area.height)
    case "fill": return area
    case "keep":
        guard frame.width <= area.width, frame.height <= area.height else { return nil }
        return CGRect(x:floor(area.midX-frame.width/2), y:floor(area.midY-frame.height/2),
                      width:frame.width, height:frame.height)
    default: return nil
    }
}

func eligible(_ target: Target) -> CGRect? {
    guard target.valid, !target.app.isHidden, target.minimized == false, let w = target.window,
          attribute(w, "AXFullScreen") as? Bool == false,
          attribute(w, kAXSubroleAttribute) as? String == kAXStandardWindowSubrole,
          let frame = readFrame(w), !frame.isEmpty else { return nil }
    return frame
}

func writable(_ w: AXUIElement, _ key: String) -> Bool {
    var flag: DarwinBoolean = false
    return AXUIElementIsAttributeSettable(w, key as CFString, &flag) == .success && flag.boolValue
}

func matchesPlacement(_ actual: CGRect, _ requested: CGRect) -> Bool {
    abs(actual.minX - requested.minX) <= 1 && abs(actual.minY - requested.minY) <= 1 &&
    abs(actual.maxX - requested.maxX) <= 1 && abs(actual.maxY - requested.maxY) <= 1
}

struct Layout {
    let target: Target
    let before, after: CGRect
    let screens: [Display]
    let undo: Bool
    var restoreFirst = false
    var minimizeLast = false
    let deadline = ProcessInfo.processInfo.systemUptime + 60

    var ready: Bool {
        guard let w = target.window, ProcessInfo.processInfo.systemUptime < deadline,
              screens == displays() else { return false }
        if restoreFirst {
            return target.minimized == true && stateSupported(target) && readFrame(w) == before
        }
        guard eligible(target) == before else { return false }
        return writable(w, kAXPositionAttribute) &&
            (before.size == after.size || writable(w, kAXSizeAttribute))
    }

    func apply() -> Row {
        guard ready, let w = target.window else { return ["status":"changed"] }
        if restoreFirst {
            guard AXUIElementSetAttributeValue(w, kAXMinimizedAttribute as CFString, kCFBooleanFalse) == .success
                else { return ["status":"stateUnknown"] }
            for _ in 0..<30 {
                RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.08))
                if eligible(target) == before { break }
            }
            guard let actual = eligible(target), screens == displays() else { return ["status":"layoutUnknown"] }
            // A restore alone is reversible even when the resize fails or is unnecessary.
            remember(.state(WindowStateChange(target:target, minimize:true, frame:actual)))
            if matchesPlacement(actual, after) { return ["status":"placed", "geometry":describeFrame(actual)] }
            guard actual == before, writable(w, kAXPositionAttribute),
                  before.size == after.size || writable(w, kAXSizeAttribute) else {
                return ["status":"restoreOnly"]
            }
        }
        var point = after.origin, size = after.size
        guard let position = AXValueCreate(.cgPoint, &point), let dimensions = AXValueCreate(.cgSize, &size)
            else { return ["status":"changed"] }
        // Move first so the destination display governs size constraints.
        let moved = AXUIElementSetAttributeValue(w, kAXPositionAttribute as CFString, position)
        if moved == .success && before.size != after.size && target.valid {
            if AXUIElementSetAttributeValue(w, kAXSizeAttribute as CFString, dimensions) == .success,
               let actual = readFrame(w), actual.origin != point, target.valid {
                _ = AXUIElementSetAttributeValue(w, kAXPositionAttribute as CFString, position)
            }
        }
        for _ in 0..<12 {
            RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.08))
            if readFrame(w) == after { break }
        }
        guard let actual = eligible(target), displays() == screens else { return ["status":"layoutUnknown"] }
        if actual == after && undo {
            history.removeLast()
            if minimizeLast {
                let finish = WindowStateChange(target:target, minimize:true, frame:actual)
                remember(.state(finish))
                let result = finish.apply(undo:true)
                return result["status"] as? String == "minimized" ? result : ["status":"geometryOnly"]
            }
        } else if actual != before {
            let reverse = Layout(target:target, before:actual, after:undo ? after : before,
                                 screens:screens, undo:true, minimizeLast:restoreFirst || minimizeLast)
            if restoreFirst || undo { history.removeLast() }
            remember(.layout(reverse))
        }
        let verified = actual == after || (!undo && actual != before && matchesPlacement(actual, after))
        return ["status":verified ? "placed" : actual == before ? "unchanged" : "partial",
                "geometry":describeFrame(actual)]
    }
}

enum Inverse {
    case layout(Layout)
    case state(WindowStateChange)
}
var history = [Inverse]()
func remember(_ inverse: Inverse) {
    history.append(inverse)
    if history.count > 10 { history.removeFirst() }
}
var layout: Layout?
func previewLayout(_ input: Row, undo: Bool) -> Row {
    let plan: Layout
    var label = ""
    if undo {
        guard let entry = history.last else { return ["status":"emptyUndo"] }
        switch entry {
        case .state(let last):
            let reverse = WindowStateChange(target:last.target, minimize:last.minimize, frame:last.frame,
                                            screens:last.screens)
            guard reverse.ready else { return ["status":"undoChanged"] }
            stateChange = reverse
            undoState = true
            var row = last.target.describe()
            row["status"] = "undoStatePreview"
            row["action"] = last.minimize ? "minimize" : "restore"
            return row
        case .layout(let last):
            plan = Layout(target:last.target, before:last.before, after:last.after, screens:last.screens,
                          undo:true, minimizeLast:last.minimizeLast)
        }
    } else {
        guard let id = input["id"] as? Int, let target = choices[id] else { return ["status":"changed"] }
        guard target.valid, let w = target.window else { return ["status":"changed"] }
        let restore = target.minimized == true
        if restore && input["mode"] as? String != "fill" { return ["status":"needsRestore"] }
        guard let frame = restore ? readFrame(w) : eligible(target), !frame.isEmpty else {
            return ["status":restore ? "needsRestore" : "unsupported"]
        }
        let screens = displays()
        guard let request = input["display"] as? String,
              let screen = destination(screens, frame, request) else { return ["status":"display"] }
        label = (screen.builtin ? "MacBook" : "External") + " · " + describeFrame(screen.area)
        guard let mode = input["mode"] as? String, let dest = placement(frame, screen.area, mode)
            else { return ["status":"tooLarge"] }
        if !restore && matchesPlacement(frame, dest) { return ["status":"same"] }
        plan = Layout(target:target, before:frame, after:dest, screens:screens, undo:false, restoreFirst:restore)
    }
    guard plan.ready else { return ["status":undo ? "undoChanged" : "unsupported"] }
    layout = plan
    return ["status":"layoutPreview", "name":plan.target.name, "before":describeFrame(plan.before),
            "after":describeFrame(plan.after), "destination":label, "restoreFirst":plan.restoreFirst, "minimizeLast":plan.minimizeLast]
}

struct WindowStateChange {
    let target: Target
    let minimize: Bool
    let frame: CGRect?
    let deadline = ProcessInfo.processInfo.systemUptime + 60

    var screens = displays()
    var ready: Bool {
        guard ProcessInfo.processInfo.systemUptime < deadline, let w = target.window else { return false }
        return displays() == screens && stateSupported(target) && readFrame(w) == frame &&
            target.minimized == !minimize
    }

    func apply(undo: Bool) -> Row {
        guard ready, let w = target.window else {
            return ["status":"changed"]
        }
        let value: CFBoolean = minimize ? kCFBooleanTrue : kCFBooleanFalse
        guard AXUIElementSetAttributeValue(w, kAXMinimizedAttribute as CFString, value) == .success
            else { return ["status":"stateUnknown"] }
        for _ in 0..<30 {
            RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.08))
            if target.valid && target.minimized == minimize {
                if undo {
                    history.removeLast()
                } else {
                    remember(.state(WindowStateChange(target:target, minimize:!minimize, frame:readFrame(w))))
                }
                return ["status":minimize ? "minimized" : "restored"]
            }
        }
        return ["status":"stateUnknown"]
    }
}

func stateSupported(_ target: Target) -> Bool {
    guard target.valid, !target.app.isHidden, let w = target.window,
          listedWindow(w),
          writable(w, kAXMinimizedAttribute) else { return false }
    // A minimized window may lose its frame and AXFullScreen attribute.
    return target.minimized == true || (attribute(w, "AXFullScreen") as? Bool == false && readFrame(w) != nil)
}

var stateChange: WindowStateChange?
var undoState = false
func handle(_ input: Row) -> Row {
    let newWindow = creation
    creation = nil
    let plan = pending
    pending = nil
    let command = input["command"] as? String ?? ""
    let proposed = layout
    layout = nil
    let change = stateChange
    stateChange = nil
    let reversing = undoState
    undoState = false
    if command == "applyState" { return change?.apply(undo:reversing) ?? ["status":"changed"] }
    if command == "minimize" || command == "restore" {
        guard let id = input["id"] as? Int, let target = choices[id] else { return ["status":"changed"] }
        guard let w = target.window, let current = target.minimized else {
            return ["status":"stateUnsupported"]
        }
        let minimize = command == "minimize"
        if current == minimize { return ["status":current ? "alreadyMinimized" : "alreadyRestored"] }
        guard stateSupported(target) else { return ["status":"stateUnsupported"] }
        let frame = readFrame(w)
        stateChange = WindowStateChange(target:target, minimize:minimize, frame:frame)
        return ["status":"statePreview", "action":command, "name":target.name, "geometry":geometry(w)]
    }
    if command == "place" || command == "undo" { return previewLayout(input, undo:command == "undo") }
    if command == "applyLayout" { return proposed?.apply() ?? ["status":"changed"] }
    if command == "cancel" { return ["status":"cancelled"] }
    if command == "create" {
        return newWindow?.perform() ?? ["status":"changed"]
    }
    if command == "apply" {
        guard let (target, restore, deadline) = plan,
              ProcessInfo.processInfo.systemUptime < deadline, target.valid,
              target.minimized == restore else { return ["status":"changed"] }
        if target.selected { return ["status":"already"] }
        let old = currentTarget()
        if let w = target.window, restore {
            guard AXUIElementSetAttributeValue(w, kAXMinimizedAttribute as CFString,
                                              kCFBooleanFalse) == .success
                else { return ["status":"unverified"] }
        }
        if workspace.frontmostApplication != target.app {
            _ = target.app.activate(options: [])
        }
        if let w = target.window {
            _ = AXUIElementSetAttributeValue(w, kAXMainAttribute as CFString, kCFBooleanTrue)
            _ = AXUIElementSetAttributeValue(target.root, kAXFocusedWindowAttribute as CFString, w)
            _ = AXUIElementPerformAction(w, kAXRaiseAction as CFString)
        }
        for _ in 0..<30 {
            RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.08))
            if target.selected {
                previous = old
                return ["status":"verified"]
            }
        }
        return ["status":"unverified"]
    }

    let target: Target
    switch command {
    case "openExisting", "openAdditional":
        guard let name = input["name"] as? String, let app = verifiedApp(name),
              let (_, _, title) = supported[name] else { return ["status":"changed"] }
        let root = AXUIElementCreateApplication(app.processIdentifier)
        if title.isEmpty {
            if AXIsProcessTrusted() {
                guard let items = standard(root), items.count == 1 else { return ["status":"unavailable"] }
                target = Target(app: app, window: items[0])
            } else {
                target = Target(app: app, window: nil)
            }
        } else {
            guard AXIsProcessTrusted() else { return ["status":"access"] }
            guard let items = standard(root) else { return ["status":"unavailable"] }
            if command == "openExisting", let first = items.first {
                let current = focused(root)
                let selected = items.first { item in current.map { CFEqual(item, $0) } ?? false }
                let visible = items.first { Target(app: app, window: $0).minimized == false }
                target = Target(app: app, window: selected ?? visible ?? first)
            } else {
                guard newMenu(root, title) != nil else { return ["status":"unavailable"] }
                creation = Creation(name: name, app: app, originals: items)
                return ["status":"offer", "count":items.count]
            }
        }
    case "back":
        guard let last = previous else { return ["status":"noPrevious"] }
        target = last
    case "select":
        guard let id = input["id"] as? Int, let chosen = choices[id]
            else { return ["status":"changed"] }
        target = chosen
    case "list", "app":
        let name = input["name"] as? String
        guard name != nil || command == "list" else { return ["status":"invalid"] }
        let matches = workspace.runningApplications.filter { app in
            guard app.activationPolicy == .regular else { return false }
            guard let name = name else { return true }
            if ["visual studio code", "vs code", "vscode"].contains(name.lowercased()) {
                return app.bundleIdentifier == "com.microsoft.VSCode"
            }
            return app.localizedName?.caseInsensitiveCompare(name) == .orderedSame
        }
        if name != nil && matches.count != 1 {
            return ["status": matches.isEmpty ? "missing" : "ambiguous"]
        }
        if command == "list" {
            guard AXIsProcessTrusted() else { return ["status":"access"] }
            var rows = [Row]()
            var issues = [Row]()
            choices = choices.filter { !$0.value.app.isTerminated }
            for app in matches {
                let root = AXUIElementCreateApplication(app.processIdentifier)
                AXUIElementSetMessagingTimeout(root, 0.5)
                var value: CFTypeRef?
                let result = AXUIElementCopyAttributeValue(root, kAXWindowsAttribute as CFString, &value)
                guard result == .success, let items = value as? [AXUIElement] else {
                    if name != nil { return ["status":"unavailable"] }
                    let reason: String
                    switch result {
                    case .cannotComplete: reason = "Accessibility request did not complete"
                    case .attributeUnsupported: reason = "Window listing unsupported"
                    case .noValue: reason = "No window list reported"
                    default: reason = "Window list unavailable (AX code \(result.rawValue))"
                    }
                    issues.append(["name":app.localizedName ?? "Unknown app", "reason":reason])
                    continue
                }
                // Reconcile only this app. Never recycle numbers or match by title or frame.
                choices = choices.filter { pair in
                    guard pair.value.app == app, let old = pair.value.window else { return true }
                    return items.contains { CFEqual(old, $0) }
                }
                for w in items where listedWindow(w) {
                    let entry = Target(app: app, window: w)
                    let existing = choices.first { pair in
                        pair.value.app == app && pair.value.window.map { CFEqual($0, w) } == true
                    }
                    if existing == nil { serial += 1 }
                    let id = existing?.key ?? serial
                    choices[id] = entry
                    var row = entry.describe()
                    row["id"] = id
                    row["focused"] = entry.selected
                    rows.append(row)
                }
            }
            return ["status":"listed", "windows":rows, "skipped":issues.count, "issues":issues]
        }
        target = Target(app: matches[0], window: nil)
    default: return ["status":"invalid"]
    }
    guard target.valid else { return ["status":"changed"] }
    guard let restore = target.minimized else { return ["status":"unavailable"] }
    if target.selected { return ["status":"already"] }
    pending = (target, restore, ProcessInfo.processInfo.systemUptime + 60)
    var result = target.describe()
    result["status"] = "preview"
    return result
}

while let line = readLine() {
    RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.03))
    guard let request = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? Row
        else { break }
    let result = handle(request)
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: result) + Data([10]))
}
