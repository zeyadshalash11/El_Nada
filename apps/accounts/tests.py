from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from apps.core.models import Branch

User = get_user_model()


class AccountsAuthTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.branch = Branch.objects.create(code='BR-AUTH', name='Auth Test Branch')
        self.user = User.objects.create_user(
            username='testuser',
            email='testuser@nada-erp.com',
            password='testpassword123',
            role=User.Role.ACCOUNTANT,
            branch=self.branch
        )

    def test_custom_user_fields(self):
        self.assertEqual(self.user.role, User.Role.ACCOUNTANT)
        self.assertEqual(self.user.branch, self.branch)
        self.assertFalse(self.user.is_admin_role)

    def test_login_page_renders(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sign in to your account')

    def test_login_success(self):
        login_success = self.client.login(username='testuser', password='testpassword123')
        self.assertTrue(login_success)

    def test_logout(self):
        self.client.login(username='testuser', password='testpassword123')
        response = self.client.get(reverse('accounts:logout'))
        self.assertRedirects(response, reverse('accounts:login'))

    def test_admin_add_user_view_renders_and_saves(self):
        admin_user = User.objects.create_superuser(
            username='super_admin',
            email='super@nada.com',
            password='superpassword123'
        )
        self.client.login(username='super_admin', password='superpassword123')

        # Test GET /admin/accounts/user/add/ renders without FieldError
        response = self.client.get('/admin/accounts/user/add/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Add User')

        # Test POST creates user successfully
        post_data = {
            'username': 'new_staff_member',
            'password1': 'StaffPass12345!',
            'password2': 'StaffPass12345!',
            'email': 'staff@nada-erp.com',
            'first_name': 'Staff',
            'last_name': 'Member',
            'role': User.Role.ACCOUNTANT,
            'branch': str(self.branch.id),
            'phone': '+201099999999',
            '_save': 'Save',
        }
        post_response = self.client.post('/admin/accounts/user/add/', post_data)
        self.assertEqual(post_response.status_code, 302)
        self.assertTrue(User.objects.filter(username='new_staff_member').exists())

    def test_login_post_redirects_to_dashboard_by_default(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'testuser',
            'password': 'testpassword123',
        })
        self.assertRedirects(response, reverse('core:dashboard'))

    def test_login_post_redirects_to_safe_next_url(self):
        staff_user = User.objects.create_user(
            username='staff_op',
            email='staff@nada-erp.com',
            password='staffpassword123',
            is_staff=True,
            branch=self.branch
        )
        response = self.client.post(f"{reverse('accounts:login')}?next=/admin/", {
            'username': 'staff_op',
            'password': 'staffpassword123',
        })
        self.assertRedirects(response, '/admin/')

    def test_login_post_disallows_unsafe_next_url(self):
        response = self.client.post(f"{reverse('accounts:login')}?next=https://malicious.com", {
            'username': 'testuser',
            'password': 'testpassword123',
        })
        self.assertRedirects(response, reverse('core:dashboard'))

    def test_login_invalid_credentials_preserves_username(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'preserved_operator',
            'password': 'incorrect_password',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Authentication Failed')
        self.assertContains(response, 'value="preserved_operator"')

    def test_login_page_assets_and_design_system(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'custom_admin.css')
        self.assertContains(response, 'alnada-logo.png')
        self.assertContains(response, 'slider3.jpg')
        self.assertContains(response, 'Al Nada Oil Services Free Zone')
