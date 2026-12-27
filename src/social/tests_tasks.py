from django.contrib.auth import get_user_model
from django.test import TestCase

from social.models import Follow, Notification, Post
from social.tasks import notify_users

User = get_user_model()


class NotifyUsersTaskTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="author", email="author@example.com", password="pass"
        )
        self.follower = User.objects.create_user(
            username="follower", email="follower@example.com", password="pass"
        )

    def test_notify_users_no_followers(self):
        post = Post.objects.create(title="No followers", content="content", author=self.author)
        # Ensure no followers
        Notification.objects.all().delete()
        # Call the task's run method to execute synchronously (bind=True handled by Task)
        notify_users.run(post.pk)
        # No notifications created
        self.assertEqual(Notification.objects.count(), 0)

    def test_notify_users_with_followers(self):
        post = Post.objects.create(title="With followers", content="content", author=self.author)
        # Create follow record (follower follows author)
        Follow.objects.create(follower=self.follower, followed=self.author)
        Notification.objects.all().delete()
        # Call the task's run method to execute synchronously (bind=True handled by Task)
        notify_users.run(post.pk)
        self.assertEqual(Notification.objects.filter(user=self.follower).count(), 1)
