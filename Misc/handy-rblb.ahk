#Requires AutoHotkey v2.0
#SingleInstance Force

LB := 0x0100   ; Left bumper
RB := 0x0200   ; Right bumper
combo := LB | RB

held := false
ActionDelay := 1500   ; ms to wait after release for Handy to paste the text

SetTimer(Poll, 15)

IsFullscreenApp() {
    DllCall("shell32\SHQueryUserNotificationState", "UInt*", &state := 0)
    return state = 2 || state = 3 || state = 4
}

SubmitText() {
    if !IsFullscreenApp()
        Send("{Enter}")
}

CancelText() {
    if !IsFullscreenApp()
        Send("^z")   ; remove the text Handy pasted
}

Poll() {
    global held
    state := Buffer(16, 0)
    buttons := 0
    Loop 4 {
        if DllCall("XInput1_4\XInputGetState", "UInt", A_Index - 1, "Ptr", state) = 0
            buttons |= NumGet(state, 4, "UShort")
    }
    lbDown := (buttons & LB) != 0
    rbDown := (buttons & RB) != 0

    if !held {
        if lbDown && rbDown && !IsFullscreenApp() {
            held := true
            SetTimer(SubmitText, 0)   ; clear anything left over from a previous dictation
            SetTimer(CancelText, 0)
            Send("{Ctrl down}{Space down}")
        }
    } else if !lbDown || !rbDown {
        held := false
        Send("{Space up}{Ctrl up}")
        if !lbDown
            SetTimer(SubmitText, -ActionDelay)   ; LB released first (or both together): submit
        else
            SetTimer(CancelText, -ActionDelay)   ; RB released first: cancel
    }
}
