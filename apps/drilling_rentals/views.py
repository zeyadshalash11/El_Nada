from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Sum, Count, Q
from django.utils import timezone
from django.views.generic import ListView, DetailView
from .models import DrillingTool, RentalContract, MobilizationTicket, ToolInspectionCert


class RentalContractListView(LoginRequiredMixin, ListView):
    model = RentalContract
    template_name = 'drilling_rentals/contract_list.html'
    context_object_name = 'contracts'
    paginate_by = 20

    def get_queryset(self):
        qs = super().get_queryset().prefetch_related('tools')
        search = self.request.GET.get('search', '').strip()
        status = self.request.GET.get('status', '').strip()
        if search:
            qs = qs.filter(
                Q(contract_number__icontains=search) |
                Q(client_name__icontains=search) |
                Q(rig_name__icontains=search) |
                Q(well_name__icontains=search)
            )
        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['status_choices'] = RentalContract.ContractStatus.choices
        context['active_contracts_count'] = RentalContract.objects.filter(status=RentalContract.ContractStatus.ACTIVE).count()
        context['total_day_rate_active'] = RentalContract.objects.filter(status=RentalContract.ContractStatus.ACTIVE).aggregate(
            total=Sum('day_rate_usd')
        )['total'] or 0
        return context


class RentalContractDetailView(LoginRequiredMixin, DetailView):
    model = RentalContract
    template_name = 'drilling_rentals/contract_detail.html'
    context_object_name = 'contract'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        contract = self.get_object()
        context['rental_days'] = contract.calculate_rental_days()
        context['total_cost'] = contract.calculate_total_rental_cost()
        context['tickets'] = contract.mobilization_tickets.all()
        return context


from apps.core.models import Branch


class DrillingToolListView(LoginRequiredMixin, ListView):
    model = DrillingTool
    template_name = 'drilling_rentals/tool_list.html'
    context_object_name = 'tools'
    paginate_by = 25

    def get_active_branch(self):
        active_branch_id = self.request.session.get('active_branch_id')
        active_branch = None
        if active_branch_id:
            try:
                active_branch = Branch.objects.filter(id=int(active_branch_id), is_active=True).first()
            except (ValueError, TypeError):
                active_branch = None
        if not active_branch and getattr(self.request.user, 'branch', None) and self.request.user.branch.is_active:
            active_branch = self.request.user.branch
        if not active_branch:
            active_branch = Branch.objects.filter(is_active=True).first()
        return active_branch

    @staticmethod
    def get_branch_filter(branch):
        if not branch:
            return Q(pk__in=[])

        BROAD_REGIONS = {'cairo', 'alexandria', 'suez', 'sinai', 'giza', 'egypt', 'delta'}
        FACILITY_SUFFIXES = {
            'hub', 'hubs', 'yard', 'yards', 'base', 'bases', 'facility', 'facilities',
            'depot', 'depots', 'office', 'offices', 'center', 'centre', 'centers', 'centres',
            'station', 'stations', 'terminal', 'terminals', 'logistics', 'operations',
            'operational', 'plant', 'plants', 'branch', 'branches', 'warehouse', 'warehouses',
            'complex', 'site', 'sites', 'headquarters', 'hq'
        }

        terms = set()
        terms.add(branch.name.strip())
        terms.add(branch.code.strip())

        if '-' in branch.code:
            prefix = branch.code.rsplit('-', 1)[0].strip()
            if len(prefix) >= 4:
                terms.add(prefix)

        words = branch.name.replace('-', ' ').replace('/', ' ').split()
        cleaned = list(words)
        while len(cleaned) > 1 and cleaned[-1].lower().strip('.,') in FACILITY_SUFFIXES:
            cleaned.pop()
            cand = ' '.join(cleaned)
            cand_lower = cand.lower().strip()
            if cand_lower not in BROAD_REGIONS and len(cand) >= 4:
                terms.add(cand)

        name_lower = branch.name.lower()
        code_lower = branch.code.lower()

        # Distinctive compound aliases for Cairo HQ
        if ('cairo' in name_lower and any(k in name_lower for k in ['hq', 'headquarters', 'maadi'])) or 'cai-hq' in code_lower:
            terms.update(['cairo headquarters', 'cairo maadi', 'cairo hq', 'maadi hq'])

        if 'port said' in name_lower:
            terms.add('port said')

        if 'gharib' in name_lower:
            terms.add('ras gharib')

        if 'sokhna' in name_lower:
            terms.add('sokhna')

        loc_q = Q()
        ticket_origin_q = Q()
        for term in terms:
            loc_q |= Q(current_location__icontains=term)
            ticket_origin_q |= Q(mobilization_tickets__origin__icontains=term)

        # Tools physically in yard (not on rent): matched by current yard location
        yard_loc_q = (
            ~Q(status=DrillingTool.ToolStatus.ON_RENT) &
            loc_q
        )

        # Tools on rig rental: matched strictly by active dispatch origin yard
        active_ticket_q = (
            Q(status=DrillingTool.ToolStatus.ON_RENT) &
            ticket_origin_q &
            Q(mobilization_tickets__status__in=[
                MobilizationTicket.TicketStatus.PREPARED,
                MobilizationTicket.TicketStatus.IN_TRANSIT,
                MobilizationTicket.TicketStatus.DELIVERED,
            ])
        )

        return yard_loc_q | active_ticket_q

    def get_queryset(self):
        qs = super().get_queryset()
        search = self.request.GET.get('search', '').strip()
        tool_type = self.request.GET.get('tool_type', '').strip()
        status = self.request.GET.get('status', '').strip()

        active_branch = self.get_active_branch()
        if active_branch:
            qs = qs.filter(self.get_branch_filter(active_branch)).distinct()
        else:
            qs = qs.none()

        if search:
            qs = qs.filter(
                Q(serial_number__icontains=search) |
                Q(api_connection__icontains=search) |
                Q(grade__icontains=search) |
                Q(description__icontains=search) |
                Q(current_location__icontains=search)
            )
        if tool_type:
            qs = qs.filter(tool_type=tool_type)
        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        active_branch = self.get_active_branch()
        context['active_branch'] = active_branch
        context['tool_types'] = DrillingTool.ToolType.choices
        context['status_choices'] = DrillingTool.ToolStatus.choices

        base_tools = DrillingTool.objects.all()
        if active_branch:
            base_tools = base_tools.filter(self.get_branch_filter(active_branch)).distinct()
        else:
            base_tools = base_tools.none()

        context['available_count'] = base_tools.filter(status=DrillingTool.ToolStatus.AVAILABLE).count()
        context['on_rent_count'] = base_tools.filter(status=DrillingTool.ToolStatus.ON_RENT).count()
        context['inspection_due_count'] = base_tools.filter(status=DrillingTool.ToolStatus.INSPECTION_DUE).count()
        context['in_active_yard_count'] = context['available_count']
        return context


class MobilizationTicketPrintView(LoginRequiredMixin, DetailView):
    model = MobilizationTicket
    template_name = 'drilling_rentals/ticket_print.html'
    context_object_name = 'ticket'

    def get_queryset(self):
        return super().get_queryset().select_related('contract').prefetch_related(
            'tools__inspection_certificates'
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        ticket = self.object
        tools_with_certs = []
        for tool in ticket.tools.all():
            certs = sorted(
                tool.inspection_certificates.all(),
                key=lambda c: (c.expiry_date or timezone.now().date()),
                reverse=True
            )
            latest_cert = certs[0] if certs else None
            tools_with_certs.append({
                'tool': tool,
                'latest_cert': latest_cert,
            })
        context['dispatched_items'] = tools_with_certs
        context['contract'] = ticket.contract
        return context


