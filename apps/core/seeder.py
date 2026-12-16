from decimal import Decimal
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.core.models import Branch
from apps.drilling_rentals.models import (
    DrillingTool,
    RentalContract,
    ToolInspectionCert,
    MobilizationTicket,
)
from apps.logistics_freight.models import (
    FreeZoneShipment,
    DispatchManifest,
)
from apps.inventory_supplies.models import (
    ItemCategory,
    InventoryItem,
    WarehouseStock,
    StockMovement,
)


def run_seeder(stdout_write=print):
    """
    Populates foundational base data & Phase 1 operational entities for Nada ERP:
    - 2 Branches (Cairo Headquarters & Cairo Free Zone Hub)
    - 1 Superuser / Admin (admin / admin123)
    - Drilling Tools Fleet (Drill Pipe, HWDP, Drill Collars, Stabilizers, Hole Openers)
    - Tool Inspection Certificates (TUV, Tuboscope NDT / MPI)
    - Rental Contracts (GUPCO, Petrobel, Agiba, BAPETCO) with day rates
    - Mobilization Tickets (Rig dispatches)
    - Free Zone Shipments (Alexandria, Ain Sokhna, Port Said under Law 72 of 2017)
    - Dispatch Manifests (Western Desert, Gulf of Suez, Sinai)
    """
    User = get_user_model()
    today = timezone.now().date()
    now = timezone.now()

    # 1. Primary Operational Branch (HQ)
    branch, created = Branch.objects.get_or_create(
        code='CAI-HQ',
        defaults={
            'name': 'Cairo Headquarters',
            'address': '118 St., No. 27, 3rd St., New Maadi, Cairo, Egypt',
            'phone': '+20 2 2703 8552',
            'email': 'cairo.hq@alnada-oil.com',
            'is_active': True,
        }
    )
    if created:
        stdout_write(f"Created primary branch: {branch}")
    else:
        stdout_write(f"Primary branch ready: {branch}")

    # Free Zone Logistics Hub Branch
    fz_branch, _ = Branch.objects.get_or_create(
        code='CAI-FZ-01',
        defaults={
            'name': 'Cairo Free Zone Logistics Hub',
            'address': 'Nasr City Public Free Zone, Sector C, Cairo, Egypt',
            'phone': '+20 120 777 6793',
            'email': 'freezone@alnada-oil.com',
            'is_active': True,
        }
    )
    stdout_write(f"Free Zone branch ready: {fz_branch}")

    # 2. Superuser / Admin
    admin_user, created = User.objects.get_or_create(
        username='admin',
        defaults={
            'email': 'admin@alnada-oil.com',
            'first_name': 'Zeyad',
            'last_name': 'Admin',
            'role': User.Role.ADMIN,
            'branch': branch,
            'is_staff': True,
            'is_superuser': True,
            'phone': '+20 100 000 1122'
        }
    )
    if created:
        admin_user.set_password('admin123')
        admin_user.save()
        stdout_write("Created admin user: admin / admin123")
    else:
        admin_user.branch = branch
        admin_user.role = User.Role.ADMIN
        admin_user.is_staff = True
        admin_user.is_superuser = True
        admin_user.set_password('admin123')
        admin_user.save()
        stdout_write("Verified and updated admin user: admin / admin123")

    # 3. Drilling Tools Fleet
    tool_specs = [
        # Serial, ToolType, connection, grade, OD, ID, length, hours, status, expiry_days, desc
        ('SN-DP-500-101', DrillingTool.ToolType.DRILL_PIPE, 'NC50 (4-1/2 IF)', 'S-135', Decimal('5.000'), Decimal('4.276'), Decimal('31.50'), Decimal('420.5'), DrillingTool.ToolStatus.ON_RENT, 180, '5" API Drill Pipe Range 2 S-135 19.50# NC50 Pin/Box'),
        ('SN-DP-500-102', DrillingTool.ToolType.DRILL_PIPE, 'NC50 (4-1/2 IF)', 'S-135', Decimal('5.000'), Decimal('4.276'), Decimal('31.40'), Decimal('380.0'), DrillingTool.ToolStatus.ON_RENT, 180, '5" API Drill Pipe Range 2 S-135 19.50# NC50 Pin/Box'),
        ('SN-DP-500-103', DrillingTool.ToolType.DRILL_PIPE, 'NC50 (4-1/2 IF)', 'S-135', Decimal('5.000'), Decimal('4.276'), Decimal('31.60'), Decimal('120.0'), DrillingTool.ToolStatus.AVAILABLE, 240, '5" API Drill Pipe Range 2 S-135 19.50# NC50 Pin/Box'),
        ('SN-HWDP-500-201', DrillingTool.ToolType.HWDP, 'NC50 (4-1/2 IF)', '4145H Mod', Decimal('5.000'), Decimal('3.000'), Decimal('30.50'), Decimal('580.0'), DrillingTool.ToolStatus.ON_RENT, 120, '5" Heavy Weight Drill Pipe Integral Center Wear Pad'),
        ('SN-HWDP-500-202', DrillingTool.ToolType.HWDP, 'NC50 (4-1/2 IF)', '4145H Mod', Decimal('5.000'), Decimal('3.000'), Decimal('30.50'), Decimal('210.0'), DrillingTool.ToolStatus.AVAILABLE, 200, '5" Heavy Weight Drill Pipe Integral Center Wear Pad'),
        ('SN-DC-800-301', DrillingTool.ToolType.DRILL_COLLAR, '6-5/8 REG', '4145H Mod', Decimal('8.000'), Decimal('2.812'), Decimal('31.00'), Decimal('750.0'), DrillingTool.ToolStatus.ON_RENT, 90, '8" Spiral Drill Collar with Slip & Elevator Recess'),
        ('SN-DC-650-302', DrillingTool.ToolType.DRILL_COLLAR, '4-1/2 IF', '4145H Mod', Decimal('6.500'), Decimal('2.812'), Decimal('30.80'), Decimal('190.0'), DrillingTool.ToolStatus.AVAILABLE, 210, '6-1/2" Slick Drill Collar API Spec 7-1'),
        ('SN-STAB-1225-401', DrillingTool.ToolType.STABILIZER, '6-5/8 REG', '4145H Mod', Decimal('12.250'), Decimal('2.812'), Decimal('8.50'), Decimal('310.0'), DrillingTool.ToolStatus.ON_RENT, 150, '12-1/4" Integral Blade Near-Bit Stabilizer HF3000 Hardfacing'),
        ('SN-STAB-850-402', DrillingTool.ToolType.STABILIZER, '4-1/2 IF', '4145H Mod', Decimal('8.500'), Decimal('2.812'), Decimal('8.00'), Decimal('45.0'), DrillingTool.ToolStatus.AVAILABLE, 300, '8-1/2" String Stabilizer HF2000 Hardfacing'),
        ('SN-HO-1750-501', DrillingTool.ToolType.HOLE_OPENER, '7-5/8 REG', '4145H Mod', Decimal('17.500'), Decimal('3.000'), Decimal('9.00'), Decimal('160.0'), DrillingTool.ToolStatus.AVAILABLE, 270, '17-1/2" Sealed Bearing Tri-Cone Hole Opener Body'),
        ('SN-REAM-850-601', DrillingTool.ToolType.ROLLER_REAMER, '4-1/2 IF', '4145H Mod', Decimal('8.500'), Decimal('2.812'), Decimal('8.20'), Decimal('640.0'), DrillingTool.ToolStatus.MAINTENANCE, 45, '8-1/2" 3-Point Roller Reamer with Chert Cutters'),
    ]

    seeded_tools = []
    for sn, ttype, conn, gr, od, id_dim, length, hrs, st, exp_days, desc in tool_specs:
        tool, _ = DrillingTool.objects.get_or_create(
            serial_number=sn,
            defaults={
                'tool_type': ttype,
                'api_connection': conn,
                'grade': gr,
                'outer_diameter': od,
                'inner_diameter': id_dim,
                'length_feet': length,
                'cumulative_drilling_hours': hrs,
                'status': st,
                'current_location': 'Cairo Free Zone Logistics Yard' if st != DrillingTool.ToolStatus.ON_RENT else 'Field Rig Assignment',
                'inspection_expiry_date': today + timedelta(days=exp_days),
                'description': desc,
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
        seeded_tools.append(tool)
    stdout_write(f"Seeded {len(seeded_tools)} serialized drilling tools.")

    # 4. Tool Inspection Certificates
    certs_data = [
        (seeded_tools[0], 'CERT-TUB-2026-0811', 'Tuboscope Vetco (NOV)', ToolInspectionCert.InspectionType.NDT, 30, 180, ToolInspectionCert.CertResult.PASSED),
        (seeded_tools[1], 'CERT-TUB-2026-0812', 'Tuboscope Vetco (NOV)', ToolInspectionCert.InspectionType.MPI, 30, 180, ToolInspectionCert.CertResult.PASSED),
        (seeded_tools[3], 'CERT-TUV-2026-0492', 'TUV Rheinland Egypt', ToolInspectionCert.InspectionType.ULTRASONIC, 45, 120, ToolInspectionCert.CertResult.PASSED),
        (seeded_tools[5], 'CERT-BV-2026-0177', 'Bureau Veritas Oil & Gas', ToolInspectionCert.InspectionType.THREAD_GAUGING, 60, 90, ToolInspectionCert.CertResult.PASSED),
        (seeded_tools[7], 'CERT-SGS-2026-0309', 'SGS Industrial Services', ToolInspectionCert.InspectionType.MPI, 20, 150, ToolInspectionCert.CertResult.PASSED),
    ]
    for tool_obj, cnum, agency, itype, test_ago, exp_in, res in certs_data:
        ToolInspectionCert.objects.get_or_create(
            certificate_number=cnum,
            defaults={
                'tool': tool_obj,
                'inspection_agency': agency,
                'inspection_type': itype,
                'test_date': today - timedelta(days=test_ago),
                'expiry_date': today + timedelta(days=exp_in),
                'result': res,
                'notes': 'Certified for deep offshore and high-pressure drilling operations. API Spec 7-1 compliance verified.',
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
    stdout_write("Seeded tool inspection certificates.")

    # 5. Rental Contracts
    contracts_data = [
        ('RNT-2026-GUPCO-01', 'GUPCO (Gulf of Suez Petroleum Co.)', 'EDC-54', 'Morgan Marine Well-14', Decimal('1850.00'), Decimal('12500.00'), Decimal('10000.00'), 45, None, RentalContract.ContractStatus.ACTIVE, [seeded_tools[0], seeded_tools[1], seeded_tools[5]]),
        ('RNT-2026-PETRO-02', 'Petrobel (Belayim Petroleum Co.)', 'SinoTharwa-12', 'Zohr Deepwater-08', Decimal('2400.00'), Decimal('18000.00'), Decimal('15000.00'), 30, None, RentalContract.ContractStatus.ACTIVE, [seeded_tools[3], seeded_tools[7]]),
        ('RNT-2026-AGIBA-03', 'Agiba Petroleum Co.', 'El Qaher-1', 'Meleiha West Concession', Decimal('1250.00'), Decimal('8000.00'), Decimal('7000.00'), 15, None, RentalContract.ContractStatus.ACTIVE, []),
        ('RNT-2026-BAPET-04', 'BAPETCO (Badr Petroleum Co.)', 'Weatherford-88', 'BED-3 Gas Field', Decimal('1600.00'), Decimal('9500.00'), Decimal('8500.00'), 90, 10, RentalContract.ContractStatus.COMPLETED, []),
    ]

    seeded_contracts = []
    for cnum, client, rig, well, day_rate, mob, demob, start_ago, end_ago, st, tools_list in contracts_data:
        start_d = today - timedelta(days=start_ago)
        end_d = today - timedelta(days=end_ago) if end_ago else None
        contract, created = RentalContract.objects.get_or_create(
            contract_number=cnum,
            defaults={
                'client_name': client,
                'rig_name': rig,
                'well_name': well,
                'day_rate_usd': day_rate,
                'mob_fee_usd': mob,
                'demob_fee_usd': demob,
                'start_date': start_d,
                'end_date': end_d,
                'status': st,
                'notes': f'Drilling tubular package contracted with {client} under standard Egyptian upstream terms.',
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
        if tools_list:
            contract.tools.set(tools_list)
        seeded_contracts.append(contract)
    stdout_write(f"Seeded {len(seeded_contracts)} rental contracts with USD day rates.")

    # 6. Mobilization Tickets
    mob_data = [
        ('MOB-2026-081', seeded_contracts[0], 'Cairo Free Zone Logistics Hub', 'Rig EDC-54 (Ras Shukheir Yard, Gulf of Suez)', 44, 'Ibrahim Mansour', 'C-10943 / Giza', 'Eng. Karim El-Sayed (GUPCO Rig Superintendent)', MobilizationTicket.TicketStatus.DELIVERED, [seeded_tools[0], seeded_tools[1], seeded_tools[5]]),
        ('MOB-2026-082', seeded_contracts[1], 'Cairo Free Zone Logistics Hub', 'SinoTharwa-12 (Port Said Offshore Logistics Base)', 28, 'Sayed Abdel-Al', 'B-48192 / Cairo', 'Eng. Mahmoud Talaat (Petrobel Materials Man)', MobilizationTicket.TicketStatus.DELIVERED, [seeded_tools[3], seeded_tools[7]]),
        ('MOB-2026-083', seeded_contracts[2], 'Cairo Free Zone Logistics Hub', 'Rig El Qaher-1 (Meleiha Desert Base, Western Desert)', 2, 'Farouk Hassan', 'A-77314 / Alex', 'Eng. Tamer Zaki (Agiba Drilling Supervisor)', MobilizationTicket.TicketStatus.IN_TRANSIT, []),
    ]
    for tnum, cobj, orig, dest, disp_ago, drv, plt, eng, st, tools_list in mob_data:
        ticket, _ = MobilizationTicket.objects.get_or_create(
            ticket_number=tnum,
            defaults={
                'contract': cobj,
                'origin': orig,
                'destination': dest,
                'dispatch_date': now - timedelta(days=disp_ago),
                'driver_name': drv,
                'truck_plate': plt,
                'receiving_engineer': eng,
                'status': st,
                'notes': 'All thread protectors installed and pin/box visual inspection performed prior to yard release.',
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
        if tools_list:
            ticket.tools.set(tools_list)
    stdout_write("Seeded mobilization dispatch tickets.")

    # 7. Free Zone Shipments (Port of Entry under Law 72 of 2017)
    shipments_data = [
        ('MED-ALX-2026-9041', 'FZ-72-2026-0814', FreeZoneShipment.PortOfEntry.ALEXANDRIA, 'MSKU-9041285 / 40HC', 'Vallourec Tubulars France', Decimal('420000.00'), 25, 20, FreeZoneShipment.ShipmentStatus.CLEARED_TO_FREE_ZONE, '120 Joints 5" S-135 Range 2 Drill Pipe with NC50 Connections'),
        ('CMA-SKH-2026-4412', 'FZ-72-2026-0925', FreeZoneShipment.PortOfEntry.AIN_SOKHNA, 'CMAU-3382910 / 20GP', 'Cameron (Schlumberger Group)', Decimal('285000.00'), 14, 10, FreeZoneShipment.ShipmentStatus.CLEARED_TO_FREE_ZONE, 'High-pressure 10,000 PSI Gate Valves, Chokes & API 6A Replacement Spares'),
        ('MSC-PSD-2026-3180', 'FZ-72-2026-1049', FreeZoneShipment.PortOfEntry.PORT_SAID, 'MEDU-5510294 / 40HC', 'Baker Hughes Tubular Services', Decimal('560000.00'), 5, None, FreeZoneShipment.ShipmentStatus.PORT_CUSTOMS_HOLD, 'Spiral Drill Collars 8" & 6-1/2" with API Connections and Thread Gauges'),
        ('COS-SUZ-2026-1892', 'FZ-72-2026-1102', FreeZoneShipment.PortOfEntry.SUEZ, 'COSU-7192834 / Breakbulk', 'National Oilwell Varco (NOV)', Decimal('340000.00'), 2, None, FreeZoneShipment.ShipmentStatus.INSPECTION_IN_PROGRESS, 'Fluid End Expendables for Triplex Mud Pumps (Ceramic Liners, Pistons)'),
    ]

    seeded_shipments = []
    for bol, dec_num, port, cntr, shpr, val, arr_ago, clr_ago, st, desc in shipments_data:
        arr_d = today - timedelta(days=arr_ago)
        clr_d = today - timedelta(days=clr_ago) if clr_ago else None
        shipment, _ = FreeZoneShipment.objects.get_or_create(
            bill_of_lading=bol,
            defaults={
                'customs_declaration_number': dec_num,
                'port_of_entry': port,
                'container_number': cntr,
                'shipper': shpr,
                'declared_value_usd': val,
                'customs_law_reference': 'Egyptian Free Zone Law No. 72 of 2017 Exemption',
                'arrival_date': arr_d,
                'clearance_date': clr_d,
                'status': st,
                'goods_description': desc,
                'notes': 'Duty & sales tax exempt under bonded Free Zone investment status. Destined for Cairo Free Zone Logistics Hub.',
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
        seeded_shipments.append(shipment)
    stdout_write(f"Seeded {len(seeded_shipments)} Free Zone port shipments under Law 72.")

    # 8. Dispatch Manifests (Overland Oilfield Routes)
    manifest_data = [
        ('MNF-2026-WD-014', 'Al Nada Heavy Logistics Fleet', DispatchManifest.DestinationRegion.WESTERN_DESERT, 'Rig El Qaher-1 (Meleiha Field)', 'EGY-TRANS-8821', 'Sayed Ragab', '+20 109 444 8811', 'DL-CAI-9921', 'A-88419 / Cairo', seeded_shipments[0], now - timedelta(hours=14), now + timedelta(hours=4), None, DispatchManifest.ManifestStatus.DISPATCHED, '40 joints Drill Pipe 5" S-135 + Handling Elevators'),
        ('MNF-2026-GS-028', 'Egyptian Petroleum Transport Co.', DispatchManifest.DestinationRegion.GULF_OF_SUEZ, 'Rig EDC-54 (Ras Shukheir Base)', 'EGY-TRANS-8845', 'Mohamed Hassan', '+20 114 222 3344', 'DL-GIZ-3310', 'B-19042 / Giza', seeded_shipments[1], now - timedelta(days=3), now - timedelta(days=2, hours=18), now - timedelta(days=2, hours=16), DispatchManifest.ManifestStatus.ARRIVED, 'API 6A Wellhead valves and mud pump expendable modules'),
        ('MNF-2026-SN-009', 'Sinai Star Heavy Haulage', DispatchManifest.DestinationRegion.SINAI, 'Belayim Marine Base (Abu Rudeis)', 'EGY-TRANS-8910', 'Khaled Mahmoud', '+20 122 888 1234', 'DL-ISZ-4412', 'S-55291 / Suez', None, now - timedelta(hours=6), now + timedelta(hours=8), None, DispatchManifest.ManifestStatus.DISPATCHED, '8" Spiral Drill Collars and Crossover Subs for offshore drilling campaign'),
    ]

    seeded_manifests = []
    for mnum, crr, reg, field_dest, permit, drv, phn, lic, plt, shp, dep, est, act, st, cargo in manifest_data:
        manifest, _ = DispatchManifest.objects.get_or_create(
            manifest_number=mnum,
            defaults={
                'carrier_name': crr,
                'destination_region': reg,
                'destination_field': field_dest,
                'transit_permit_number': permit,
                'driver_name': drv,
                'driver_phone': phn,
                'driver_license': lic,
                'vehicle_plate': plt,
                'shipment': shp,
                'departure_time': dep,
                'estimated_arrival_time': est,
                'actual_arrival_time': act,
                'status': st,
                'cargo_summary': cargo,
                'notes': f'Ministry of Petroleum security convoy permit {permit} attached.',
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
        seeded_manifests.append(manifest)
    stdout_write(f"Seeded {len(seeded_manifests)} overland dispatch manifests.")

    # 9. Phase 2: General Store & Inventory Catalog
    categories_data = [
        ('Wellhead & Valves', 'WH_VALVES', 'High-pressure API 6A gate valves, check valves, chokes, and casing head spools.'),
        ('Mud Pump Spares', 'MUD_PUMP', 'Ceramic bi-metal liners, pistons, fluid end valves, seats, and modules for triplex pumps.'),
        ('Lubricants & Chemicals', 'LUBRICANTS', 'API tool joint thread compounds, casing dope, valve sealants, and specialty grease.'),
        ('Pipe & Flanges', 'PIPE_FLANGES', 'Seamless line pipes, ANSI weld neck flanges, Chiksan swivels, and hammer unions.'),
        ('Consumables & PPE', 'CONSUMABLES_PPE', 'Flame-resistant workwear (FRC), safety gear, hardhats, gloves, and rig consumables.'),
    ]

    cat_map = {}
    for cname, ccode, cdesc in categories_data:
        cat, _ = ItemCategory.objects.get_or_create(
            code=ccode,
            defaults={
                'name': cname,
                'description': cdesc,
                'is_active': True,
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
        cat_map[ccode] = cat
    stdout_write(f"Seeded {len(cat_map)} inventory item categories.")

    # Inventory Items (SKU, Name, Cat, Part#, Mfr, UOM, Min, Cost, Curr, Desc)
    items_data = [
        ('WH-VLV-10K-01', "2-1/16\" 10,000 PSI API 6A FC Gate Valve", 'WH_VALVES', 'FC-10K-2116', 'Cameron (Schlumberger)', InventoryItem.UnitOfMeasure.PIECE, Decimal('3.00'), Decimal('4500.00'), InventoryItem.Currency.USD, "Cameron type 'FC' manual slab gate valve rated for 10,000 PSI working pressure, EE trim for H2S service."),
        ('WH-CHOKE-5K-02', "2\" 5,000 PSI Adjustable Positive Choke Valve", 'WH_VALVES', 'CHK-5K-02', 'FMC Technologies', InventoryItem.UnitOfMeasure.PIECE, Decimal('4.00'), Decimal('2850.00'), InventoryItem.Currency.USD, "API 6A adjustable needle and seat choke valve with carbide inserts, suitable for severe flow back service."),
        ('MP-LIN-700-01', "6-1/2\" Ceramic Bi-Metal Mud Pump Liner", 'MUD_PUMP', 'NOV-LIN-650', 'National Oilwell Varco (NOV)', InventoryItem.UnitOfMeasure.PIECE, Decimal('6.00'), Decimal('680.00'), InventoryItem.Currency.USD, "Zirconia ceramic sleeved bi-metal liner for NOV 12-P-160 and Bomco 1600 HP triplex mud pumps."),
        ('MP-VLV-API7-02', "High-Pressure Mud Pump Valve & Seat Assembly (API 7)", 'MUD_PUMP', 'MIS-VLV-701', 'Mission Products', InventoryItem.UnitOfMeasure.SET, Decimal('12.00'), Decimal('340.00'), InventoryItem.Currency.USD, "Full open 4-web API-7 roughneck valve and urethane insert seat assembly tested to 7,500 PSI."),
        ('LUB-DOPE-55G-01', "Bestolife 2000 Lead-Free Drill Pipe Tool Joint Dope", 'LUBRICANTS', 'BEST-2000-55G', 'Bestolife Corporation', InventoryItem.UnitOfMeasure.DRUM, Decimal('5.00'), Decimal('920.00'), InventoryItem.Currency.USD, "Premium non-metallic drilling thread compound for high-angle extended reach wells (55-gallon steel drum)."),
        ('LUB-VALV-5G-02', "Jet-Lube EZY-TURN Polar High-Pressure Valve Sealant", 'LUBRICANTS', 'JL-EZY-5G', 'Jet-Lube Inc.', InventoryItem.UnitOfMeasure.PAIL, Decimal('8.00'), Decimal('280.00'), InventoryItem.Currency.USD, "Hydrocarbon-resistant valve lubricant formulated for gate valves operating in cold desert nights up to 10K PSI."),
        ('FLG-WN-1500-01', "6\" ANSI Class 1500# RTJ Weld Neck Flange A105N", 'PIPE_FLANGES', 'FLG-WN-6-1500', 'Texas Flange', InventoryItem.UnitOfMeasure.PIECE, Decimal('8.00'), Decimal('410.00'), InventoryItem.Currency.USD, "ASTM A105N forged carbon steel welding neck flange, Schedule 160 bore, Ring Type Joint (RTJ) facing."),
        ('PPE-FRC-SET-01', "Offshore Flame-Resistant Coverall (FRC) Nomex IIIA", 'CONSUMABLES_PPE', 'RW-FRC-45-RD', 'Red Wing Oilfield Safety', InventoryItem.UnitOfMeasure.SET, Decimal('20.00'), Decimal('115.00'), InventoryItem.Currency.USD, "4.5 oz inherently flame-retardant anti-static coverall with high-visibility reflective bands for field crews."),
    ]

    seeded_items = {}
    for sku, name, cat_code, part, mfr, uom, min_lvl, cost, curr, desc in items_data:
        item, _ = InventoryItem.objects.get_or_create(
            item_code=sku,
            defaults={
                'name': name,
                'category': cat_map[cat_code],
                'part_number': part,
                'manufacturer': mfr,
                'unit_of_measure': uom,
                'minimum_reorder_level': min_lvl,
                'unit_cost': cost,
                'currency': curr,
                'is_active': True,
                'description': desc,
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
        seeded_items[sku] = item
    stdout_write(f"Seeded {len(seeded_items)} catalogued store inventory items.")

    # 10. Multi-Yard Warehouse Stocks (Cairo HQ vs Cairo Free Zone Logistics Hub)
    # (Item_sku, branch, qty, bin_loc)
    stocks_data = [
        ('WH-VLV-10K-01', fz_branch, Decimal('8.00'), 'Yard Bay 4 / Heavy Valve Staging'),
        ('WH-VLV-10K-01', branch, Decimal('2.00'), 'Warehouse Rack A-01'),
        ('WH-CHOKE-5K-02', fz_branch, Decimal('6.00'), 'Rack C-02 / Shelf 1'),
        ('WH-CHOKE-5K-02', branch, Decimal('1.00'), 'Rack A-03 / Shelf 2'),
        ('MP-LIN-700-01', fz_branch, Decimal('14.00'), 'Mud Pump Spares Bay 1'),
        ('MP-LIN-700-01', branch, Decimal('4.00'), 'Rack B-02 / Shelf 1'),
        ('MP-VLV-API7-02', fz_branch, Decimal('24.00'), 'Rack D-01 / Shelf 3'),
        ('MP-VLV-API7-02', branch, Decimal('8.00'), 'Rack B-03 / Shelf 2'),
        ('LUB-DOPE-55G-01', fz_branch, Decimal('18.00'), 'Bonded Chemical Bund Area B'),
        ('LUB-DOPE-55G-01', branch, Decimal('3.00'), 'Chemical Storage Shed Bay 1'),
        ('LUB-VALV-5G-02', fz_branch, Decimal('25.00'), 'Chemical Room Bay 2'),
        ('LUB-VALV-5G-02', branch, Decimal('6.00'), 'Lubricant Rack E-01'),
        ('FLG-WN-1500-01', fz_branch, Decimal('16.00'), 'Pipe & Fitting Bay 3'),
        ('FLG-WN-1500-01', branch, Decimal('2.00'), 'Yard Bay 1 - Flanges'),
        ('PPE-FRC-SET-01', fz_branch, Decimal('45.00'), 'Safety Store Room Bin 10'),
        ('PPE-FRC-SET-01', branch, Decimal('15.00'), 'Safety Cabinet HQ-01'),
    ]

    for sku, br, qty, bin_loc in stocks_data:
        WarehouseStock.objects.get_or_create(
            inventory_item=seeded_items[sku],
            branch=br,
            defaults={
                'quantity_on_hand': qty,
                'bin_location': bin_loc,
                'last_restock_date': today - timedelta(days=7),
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
    stdout_write(f"Seeded {len(stocks_data)} warehouse stock yard allocations.")

    # 11. Initial Stock Movements Ledger
    movements_data = [
        (StockMovement.MovementType.STOCK_IN, 'LUB-DOPE-55G-01', None, fz_branch, Decimal('20.00'), 'PO-2026-NOV-09', 14, 'Direct bonded import shipment from Houston via Alexandria Port cleared under Law 72.'),
        (StockMovement.MovementType.TRANSFER, 'LUB-DOPE-55G-01', fz_branch, branch, Decimal('2.00'), 'TRF-2026-004', 5, 'Inter-yard supply transfer to New Maadi base for emergency delivery rig support.'),
        (StockMovement.MovementType.STOCK_OUT, 'WH-VLV-10K-01', fz_branch, None, Decimal('2.00'), 'MOB-2026-081', 3, 'Dispatched to Rig EDC-54 (Morgan Marine Well-14) under contract RNT-2026-GUPCO-01.'),
    ]

    for mtype, sku, src, dst, qty, ref, days_ago, notes in movements_data:
        # Check if movement exists to avoid duplicate stock adjustments during re-seeding
        if not StockMovement.objects.filter(reference_number=ref, inventory_item=seeded_items[sku]).exists():
            # Create without double adjusting stock already populated above
            m = StockMovement(
                movement_type=mtype,
                inventory_item=seeded_items[sku],
                source_branch=src,
                destination_branch=dst,
                quantity=qty,
                reference_number=ref,
                movement_date=now - timedelta(days=days_ago),
                notes=notes,
                created_by=admin_user,
                updated_by=admin_user,
            )
            super(StockMovement, m).save()
    stdout_write("Seeded stock movements audit ledger.")

    stdout_write(">>> Al Nada Oil Services ERP (Phase 1 & Phase 2 Store) Seeding Completed Successfully! <<<")
