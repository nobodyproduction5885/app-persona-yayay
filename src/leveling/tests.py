from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from personas.models import Persona

from .models import Attribute, Skill, SkillLevel


class LevelingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="testuser7", email="test7@example.com", password="password"
        )
        self.client.login(username="testuser7", password="password")
        self.persona = Persona.objects.create(
            user=self.user, name="Test Persona", description="Test Description", public=True
        )
        self.attribute = Attribute.objects.create(name="Strength", description="Strength Attribute")
        self.skill = Skill.objects.create(
            name="Powerlifting", attribute=self.attribute, description="Powerlifting Skill"
        )

    def test_attribute_list_view(self):
        Attribute.objects.create(name="Agility", description="Agility Attribute")

        response = self.client.get(reverse("leveling:attributes_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "leveling/leveling.html")
        self.assertEqual(response.context["mode"], "list_attributes")
        attribute_names = {attribute.name for attribute in response.context["attributes"]}
        self.assertIn(self.attribute.name, attribute_names)
        self.assertIn("Agility", attribute_names)
        self.assertContains(response, self.attribute.name)
        self.assertContains(response, "Agility")

    def test_skill_list_view(self):
        Skill.objects.create(
            name="Endurance", attribute=self.attribute, description="Endurance Skill"
        )

        response = self.client.get(reverse("leveling:skills_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "leveling/leveling.html")
        self.assertEqual(response.context["mode"], "list_skills")
        skill_names = {skill.name for skill in response.context["skills"]}
        self.assertIn(self.skill.name, skill_names)
        self.assertIn("Endurance", skill_names)
        self.assertContains(response, self.skill.name)
        self.assertContains(response, "Endurance")

    def test_create_attribute(self):
        response = self.client.post(
            reverse("leveling:create_attribute"),
            {"name": "Agility", "description": "Agility Attribute"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Attribute.objects.filter(name="Agility").exists())

    def test_create_skill(self):
        response = self.client.post(
            reverse("leveling:create_skill"),
            {"name": "Sprint", "attribute": self.attribute.id, "description": "Sprint Skill"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Skill.objects.filter(name="Sprint").exists())

    def test_add_experience(self):
        skill_level = SkillLevel.objects.create(
            persona=self.persona, skill=self.skill, experience_points=50, level=1
        )
        skill_level.add_experience(60)
        skill_level.refresh_from_db()
        self.assertEqual(skill_level.level, 2)
        self.assertEqual(skill_level.experience_points, 10)


    def test_attribute_pagination_has_stable_order_across_pages(self):
        for index in range(12):
            Attribute.objects.create(
                name=f"Paginated Attribute {index:02d}",
                description="Stable pagination fixture",
            )

        first = self.client.get(reverse("leveling:attributes_list"))
        second = self.client.get(reverse("leveling:attributes_list"), {"page": 2})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        observed = [
            obj.pk
            for response in (first, second)
            for obj in response.context["attributes"]
        ]
        expected = list(Attribute.objects.order_by("pk").values_list("pk", flat=True))
        self.assertEqual(observed, expected)

    def test_skill_pagination_has_stable_order_across_pages(self):
        for index in range(12):
            Skill.objects.create(
                name=f"Paginated Skill {index:02d}",
                attribute=self.attribute,
                description="Stable pagination fixture",
            )

        first = self.client.get(reverse("leveling:skills_list"))
        second = self.client.get(reverse("leveling:skills_list"), {"page": 2})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        observed = [
            obj.pk
            for response in (first, second)
            for obj in response.context["skills"]
        ]
        expected = list(Skill.objects.order_by("pk").values_list("pk", flat=True))
        self.assertEqual(observed, expected)
