from apps.core.models import Branch


def active_branch_context(request):
    """
    Context processor making active_branch and branches available across all templates.
    Honors session-level branch selection, user branch defaults, or first active branch.
    """
    branches = Branch.objects.filter(is_active=True)
    active_branch = None

    active_branch_id = request.session.get('active_branch_id')
    if active_branch_id:
        try:
            active_branch = branches.filter(id=int(active_branch_id)).first()
        except (ValueError, TypeError):
            active_branch = None

    if not active_branch and getattr(request, 'user', None) and request.user.is_authenticated:
        user_branch = getattr(request.user, 'branch', None)
        if user_branch and user_branch.is_active:
            active_branch = user_branch

    if not active_branch:
        active_branch = branches.first()

    return {
        'branches': branches,
        'active_branch': active_branch,
    }
