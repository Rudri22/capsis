"""User-confirmed sections with no fixed meeting time."""

def has_confirmed_no_fixed_meeting(row, confirmed):
    """Only accept a matching term/course/CRN and no contrary timed meeting."""
    key=(row.term_code,row.course,row.crn)
    return (key in confirmed and row.meeting_status=='incomplete_or_unscheduled'
            and row.timed_meetings=='0' and row.untimed_components=='0')
