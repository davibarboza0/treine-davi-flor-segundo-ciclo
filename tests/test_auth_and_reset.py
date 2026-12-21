from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

User = get_user_model()


class AuthRulesTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_cadastro_sempre_cria_cliente_e_ignora_role(self):
        url = reverse("auth-cadastro")
        resp = self.client.post(
            url,
            {
                "email": "cliente@newstyle.local",
                "username": "cliente",
                "password": "SenhaForte!123",
                "role": "lojista",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data["user"]["role"], "cliente")
        self.assertIn("access", resp.data)

    def test_email_duplicado_bloqueado(self):
        User.objects.create_user(
            username="u1",
            email="dup@newstyle.local",
            password="SenhaForte!123",
            role=User.Role.CLIENTE,
        )
        resp = self.client.post(
            reverse("auth-cadastro"),
            {"email": "DUP@newstyle.local", "username": "u2", "password": "SenhaForte!123"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_lojista_seed_e_senha_invalida(self):
        call_command("seed_lojista", email="lojista@newstyle.local", password="SenhaForte!123")

        bad = self.client.post(
            reverse("auth-login"),
            {"email": "lojista@newstyle.local", "password": "errada"},
            format="json",
        )
        self.assertEqual(bad.status_code, status.HTTP_401_UNAUTHORIZED)

        ok = self.client.post(
            reverse("auth-login"),
            {"email": "lojista@newstyle.local", "password": "SenhaForte!123"},
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertEqual(ok.data["user"]["role"], "lojista")
        self.assertIn("access", ok.data)
