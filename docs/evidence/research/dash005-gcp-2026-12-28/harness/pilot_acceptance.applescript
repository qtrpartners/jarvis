on run argv
    set response to display dialog (item 1 of argv) ¬
        with title "DASH-006 owner review" default answer "" ¬
        buttons {"Reject pilot", "Review report", "Accept pilot"} ¬
        default button "Review report" giving up after 3600
    if gave up of response then return "deferred"
    return (button returned of response) & linefeed & (text returned of response)
end run
