// Synthetic clock, displays and one fake window. No Accessibility calls.
var clockNow: TimeInterval = 0
let laptop = Display(id: 1, builtin: true, area: CGRect(x:0,y:25,width:1500,height:900))
let external = Display(id: 2, builtin: false, area: CGRect(x:-1920,y:-170,width:1920,height:1080))
var connected = [laptop, external]
func displays() -> [Display] { connected }
final class Target {
    var window: Int? = 5
    var minimized = false
    var frame = CGRect(x:30,y:50,width:600,height:450)
}
let target = Target()
func readFrame(_ w: Int) -> CGRect { target.frame }
func stateSupported(_ t: Target) -> Bool { t.window != nil }
func eligible(_ t: Target) -> CGRect? { t.minimized ? nil : t.frame }
func writable(_ w: Int, _ key: String) -> Bool { true }
let initial = target.frame
let plan = Layout(target:target, before:initial, after:external.area, screens:connected, undo:false)
let state = WindowStateChange(target:target, minimize:true, frame:initial)
precondition(plan.ready && state.ready)
for changed in [[laptop], [external], [external,laptop], [laptop,Display(id:3,builtin:false,area:external.area)],
                [laptop,Display(id:2,builtin:false,area:external.area.offsetBy(dx:1,dy:0))]] {
    connected = changed
    precondition(!plan.ready && !state.ready)
}
connected = [laptop, external]
target.frame = initial.offsetBy(dx:1,dy:0)
precondition(!plan.ready && !state.ready)
target.frame = initial
target.minimized = true
precondition(!plan.ready && !state.ready)
target.minimized = false
target.window = nil
precondition(!plan.ready && !state.ready)
target.window = 5
clockNow = 59.9
precondition(plan.ready && state.ready)
clockNow = 60
precondition(!plan.ready && !state.ready)
for i in 0..<40 {
    remember(.state(WindowStateChange(target:target,minimize:true,frame:initial.offsetBy(dx:CGFloat(i),dy:0))))
    precondition(history.count == min(10,i+1))
}
for i in (30..<40).reversed() {
    guard case .state(let entry) = history.removeLast() else { fatalError() }
    precondition(entry.frame == initial.offsetBy(dx:CGFloat(i),dy:0))
}
for x in [-1921, 1500, 0] {
    for y in [-1080, 25, 925] {
        for width in 1400...1500 {
            let area = CGRect(x:x,y:y,width:width,height:900)
            let screen = Display(id:2,builtin:false,area:area)
            let left = placement(initial, area, "left")!
            let right = placement(initial, area, "right")!
            precondition(left.maxX == right.minX && left.union(right) == area)
            precondition(area.contains(placement(initial, area, "keep")!))
            if !area.intersects(laptop.area) {
                precondition(destination([screen,laptop], initial, "other") == screen)
            }
        }
    }
}
