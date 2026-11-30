"""Karen's tree-extension routes. Explicit any-section permission wins first."""
LABELS={'requested section','another section','rejected','new section'}


def requested_crns(request):
    return {str(c) for c in request.get('requested_crns',[]) if c} | ({str(request['requested_crn'])} if request.get('requested_crn') else set())


def route_requests(requests):
    routes={}
    for row in requests:
        rid=row['request_id']
        if rid in routes:
            raise ValueError('Duplicate request in tree routing')
        if row.get('prediction') not in LABELS:
            raise ValueError('Unknown tree category')
        any_section=row.get('any_section',False)
        if type(any_section) is not bool:
            raise ValueError('Any-section permission must be explicit true or false')
        routes[rid]='joker' if any_section else row['prediction']
    return routes


def allowed_by_route(request, option, route):
    wanted=requested_crns(request)
    if route=='joker':
        return True
    if route=='another section':
        from course_identity import equivalent_crns
        same_sections=set().union(*(equivalent_crns(request.get('term_code',''),c) for c in wanted))
        return bool(wanted) and str(option['crn']) not in same_sections
    if route=='requested section':
        return len(wanted)==1 and str(option['crn']) in wanted
    return False
