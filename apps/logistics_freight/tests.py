from decimal import Decimal
from datetime import date, timedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Branch
from apps.logistics_freight.models import FreeZoneShipment, DispatchManifest, Driver, Vehicle

User = get_user_model()


class LogisticsFreightModelTest(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(code='CAI-FZ-01', name='Cairo Free Zone')
        self.user = User.objects.create_user(
            username='logistics_officer',
            email='logistics@alnada.com',
            password='testpassword',
            role=User.Role.ADMIN,
            branch=self.branch,
            is_staff=True,
            is_superuser=True,
        )
        self.shipment = FreeZoneShipment.objects.create(
            bill_of_lading='BOL-TEST-7711',
            customs_declaration_number='FZ-72-TEST-001',
            port_of_entry=FreeZoneShipment.PortOfEntry.ALEXANDRIA,
            container_number='MSKU-9922001',
            shipper='Vallourec France',
            consignee='Al Nada Oil Services Free Zone',
            goods_description='5" S-135 Drill Pipe',
            declared_value_usd=Decimal('250000.00'),
            arrival_date=date(2026, 2, 1),
            clearance_date=date(2026, 2, 5),
            status=FreeZoneShipment.ShipmentStatus.CLEARED_TO_FREE_ZONE,
            created_by=self.user,
        )

    def test_shipment_str_and_properties(self):
        self.assertIn('BOL-TEST-7711', str(self.shipment))
        self.assertIn('Alexandria Port', str(self.shipment))
        self.assertEqual(self.shipment.declared_value_usd, Decimal('250000.00'))
        self.assertEqual(self.shipment.status, FreeZoneShipment.ShipmentStatus.CLEARED_TO_FREE_ZONE)

    def test_dispatch_manifest_creation_and_str(self):
        now = timezone.now()
        manifest = DispatchManifest.objects.create(
            manifest_number='MNF-TEST-WD-01',
            carrier_name='Al Nada Heavy Fleet',
            destination_region=DispatchManifest.DestinationRegion.WESTERN_DESERT,
            destination_field='Rig El Qaher-1 (Meleiha Field)',
            transit_permit_number='PERMIT-EGY-991',
            driver_name='Sayed Hassan',
            driver_phone='+20 100 111 2233',
            driver_license='LIC-8812',
            vehicle_plate='TRK-901 / Cairo',
            shipment=self.shipment,
            departure_time=now,
            status=DispatchManifest.ManifestStatus.DISPATCHED,
            cargo_summary='40 joints 5" Drill Pipe',
            created_by=self.user,
        )
        self.assertIn('MNF-TEST-WD-01', str(manifest))
        self.assertIn('Western Desert', str(manifest))
    def test_shipment_without_optional_dates_and_zero_value(self):
        shipment = FreeZoneShipment.objects.create(
            bill_of_lading='BOL-EDGE-ZERO',
            customs_declaration_number='FZ-72-EDGE-00',
            port_of_entry=FreeZoneShipment.PortOfEntry.SUEZ,
            container_number='NONE-BREAKBULK',
            shipper='Test Shipper',
            goods_description='Sample spares',
            declared_value_usd=Decimal('0.00'),
            arrival_date=None,
            clearance_date=None,
        )
        self.assertEqual(shipment.declared_value_usd, Decimal('0.00'))
        self.assertIsNone(shipment.arrival_date)
        self.assertIsNone(shipment.clearance_date)
        self.assertIn('BOL-EDGE-ZERO', str(shipment))

    def test_dispatch_manifest_without_shipment(self):
        manifest = DispatchManifest.objects.create(
            manifest_number='MNF-EDGE-NO-SHIPMENT',
            carrier_name='Direct Yard Transporter',
            destination_region=DispatchManifest.DestinationRegion.SINAI,
            destination_field='Belayim Field',
            transit_permit_number='PERMIT-SINAI-01',
            driver_name='Kareem Adel',
            vehicle_plate='D-9901 / Suez',
            shipment=None,  # Direct yard dispatch
        )
        self.assertIsNone(manifest.shipment)
        self.assertIn('MNF-EDGE-NO-SHIPMENT', str(manifest))

    def test_shipment_and_manifest_validation(self):
        # 1. Clearance date before arrival date
        invalid_shipment = FreeZoneShipment(
            bill_of_lading='BOL-INV-01',
            customs_declaration_number='FZ-INV-01',
            arrival_date=date(2026, 6, 10),
            clearance_date=date(2026, 6, 1),
        )
        with self.assertRaises(ValidationError):
            invalid_shipment.clean()

        # 2. Negative declared value
        neg_val_shipment = FreeZoneShipment(
            bill_of_lading='BOL-INV-02',
            customs_declaration_number='FZ-INV-02',
            declared_value_usd=Decimal('-500.00'),
        )
        with self.assertRaises(ValidationError):
            neg_val_shipment.clean()

        # 3. Manifest arrival before departure
        dep = timezone.now()
        invalid_manifest = DispatchManifest(
            manifest_number='MNF-INV-01',
            departure_time=dep,
            actual_arrival_time=dep - timedelta(hours=2),
        )
        with self.assertRaises(ValidationError):
            invalid_manifest.clean()

    def test_shipment_save_autopopulates_clearance_date(self):
        shipment = FreeZoneShipment.objects.create(
            bill_of_lading='BOL-AUTO-CLEAR',
            customs_declaration_number='FZ-AUTO-CLEAR',
            status=FreeZoneShipment.ShipmentStatus.CLEARED_TO_FREE_ZONE,
            arrival_date=timezone.now().date(),
        )
        self.assertIsNotNone(shipment.clearance_date)
        self.assertEqual(shipment.clearance_date, timezone.now().date())

    def test_manifest_save_autopopulates_departure_and_arrival_times(self):
        manifest = DispatchManifest.objects.create(
            manifest_number='MNF-AUTO-TIME',
            carrier_name='Test Fleet',
            status=DispatchManifest.ManifestStatus.DISPATCHED,
            destination_field='Rig-1',
            transit_permit_number='PRM-1',
            driver_name='Driver',
            vehicle_plate='PLT-1',
        )
        self.assertIsNotNone(manifest.departure_time)

        manifest.status = DispatchManifest.ManifestStatus.ARRIVED
        manifest.save()
        self.assertIsNotNone(manifest.actual_arrival_time)

    def test_driver_and_vehicle_models(self):
        """Verify Driver and Vehicle creation, fields, relationships, and string representation."""
        driver = Driver.objects.create(
            name='Ahmed Mansour',
            phone='+20 100 111 2222',
            national_id='29101010101234',
            license_number='LIC-998877',
            carrier_company='Al Nada Transport'
        )
        self.assertIn('Ahmed Mansour', str(driver))
        self.assertIn('+20 100 111 2222', str(driver))

        vehicle = Vehicle.objects.create(
            plate_number='ط ب ق 7814',
            vehicle_type=Vehicle.VehicleType.CRUDE_OIL_TANKER,
            carrier_company='Al Nada Fleet',
            capacity='30,000 Liters',
            assigned_driver=driver
        )
        self.assertIn('ط ب ق 7814', str(vehicle))
        self.assertIn('Crude Oil Tanker', str(vehicle))
        self.assertEqual(vehicle.assigned_driver, driver)



class LogisticsFreightViewsAndAdminTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.branch = Branch.objects.create(code='CAI-HQ', name='Cairo HQ')
        self.user = User.objects.create_user(
            username='freight_admin',
            email='freight@alnada.com',
            password='securepassword',
            role=User.Role.ADMIN,
            branch=self.branch,
            is_staff=True,
            is_superuser=True,
        )
        self.shipment = FreeZoneShipment.objects.create(
            bill_of_lading='BOL-VIEW-5544',
            customs_declaration_number='FZ-72-VIEW-55',
            port_of_entry=FreeZoneShipment.PortOfEntry.AIN_SOKHNA,
            container_number='CMAU-1234567',
            shipper='Cameron International',
            goods_description='10,000 PSI High Pressure Gate Valves',
            declared_value_usd=Decimal('180000.00'),
            arrival_date=timezone.now().date(),
            status=FreeZoneShipment.ShipmentStatus.CLEARED_TO_FREE_ZONE,
        )
        self.manifest = DispatchManifest.objects.create(
            manifest_number='MNF-VIEW-GS-02',
            carrier_name='Egyptian Petroleum Transport',
            destination_region=DispatchManifest.DestinationRegion.GULF_OF_SUEZ,
            destination_field='Rig EDC-54 (Ras Shukheir)',
            transit_permit_number='PERMIT-SUEZ-441',
            driver_name='Mohamed Taha',
            vehicle_plate='B-44102 / Giza',
            shipment=self.shipment,
            departure_time=timezone.now(),
            status=DispatchManifest.ManifestStatus.DISPATCHED,
        )

    def test_shipment_list_view_authenticated(self):
        self.client.login(username='freight_admin', password='securepassword')
        response = self.client.get(reverse('logistics_freight:shipment_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'BOL-VIEW-5544')
        self.assertContains(response, 'Ain Sokhna Port')
        self.assertContains(response, '180,000.00')

    def test_shipment_search_empty_results(self):
        self.client.login(username='freight_admin', password='securepassword')
        response = self.client.get(reverse('logistics_freight:shipment_list'), {'search': 'UNKNOWN_BOL'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No Free Zone shipments found')

    def test_manifest_list_view_authenticated(self):
        self.client.login(username='freight_admin', password='securepassword')
        response = self.client.get(reverse('logistics_freight:manifest_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'MNF-VIEW-GS-02')
        self.assertContains(response, 'Rig EDC-54 (Ras Shukheir)')
        self.assertContains(response, 'PERMIT-SUEZ-441')

    def test_manifest_search_empty_results(self):
        self.client.login(username='freight_admin', password='securepassword')
        response = self.client.get(reverse('logistics_freight:manifest_list'), {'search': 'NON_EXISTENT_MANIFEST'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No dispatch manifests found')

    def test_manifest_detail_view_authenticated(self):
        self.client.login(username='freight_admin', password='securepassword')
        response = self.client.get(reverse('logistics_freight:manifest_detail', args=[self.manifest.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'MNF-VIEW-GS-02')
        self.assertContains(response, 'Mohamed Taha')
        self.assertContains(response, 'PERMIT-SUEZ-441')

    def test_views_require_authentication(self):
        resp_shipments = self.client.get(reverse('logistics_freight:shipment_list'))
        self.assertEqual(resp_shipments.status_code, 302)
        resp_manifests = self.client.get(reverse('logistics_freight:manifest_list'))
        self.assertEqual(resp_manifests.status_code, 302)
        resp_detail = self.client.get(reverse('logistics_freight:manifest_detail', args=[self.manifest.pk]))
        self.assertEqual(resp_detail.status_code, 302)

    def test_django_admin_changelist_endpoints(self):
        self.client.login(username='freight_admin', password='securepassword')
        endpoints = [
            '/admin/logistics_freight/freezoneshipment/',
            '/admin/logistics_freight/dispatchmanifest/',
        ]
        for url in endpoints:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"Admin endpoint failed: {url}")

    def test_manifest_list_pagination(self):
        self.client.login(username='freight_admin', password='securepassword')
        manifests = [
            DispatchManifest(
                manifest_number=f'MNF-PAGE-{i:03d}',
                carrier_name='Overland Fleet',
                destination_region=DispatchManifest.DestinationRegion.WESTERN_DESERT,
                destination_field=f'Field-{i}',
                transit_permit_number=f'PERMIT-{i:03d}',
                driver_name='Driver',
                vehicle_plate='TRK-01',
            )
            for i in range(27)
        ]
        DispatchManifest.objects.bulk_create(manifests)

        response = self.client.get(reverse('logistics_freight:manifest_list'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['is_paginated'])
        self.assertContains(response, 'Showing')
        self.assertContains(response, 'Page 1 of')
        self.assertContains(response, 'Next')

        response_p2 = self.client.get(reverse('logistics_freight:manifest_list'), {'page': 2})
        self.assertEqual(response_p2.status_code, 200)
        self.assertContains(response_p2, 'Previous')
        self.assertContains(response_p2, 'Page 2 of')

