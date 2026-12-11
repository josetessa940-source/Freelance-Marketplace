from django.test import TransactionTestCase
from django.db import transaction, close_old_connections
from django.contrib.auth import get_user_model
from django.db.models import F
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from .models import Wallet


User = get_user_model()


class ConcurrentWalletTest(TransactionTestCase):

    reset_sequences = True

    def test_concurrent_wallet_operations(self):

        user = User.objects.create_user(
            username='concurrent_test',
            password='test123',
            is_client=True
        )

        Wallet.objects.create(
            user=user,
            available_balance=Decimal('100.00'),
            held_balance=Decimal('0.00')
        )

        barrier = Barrier(2)

        def withdraw_amount():
            close_old_connections()

            try:
                barrier.wait()

                with transaction.atomic():
                    wallet = Wallet.objects.select_for_update().get(
                        user=user
                    )

                    if wallet.available_balance >= Decimal('80.00'):
                        wallet.available_balance -= Decimal('80.00')
                        wallet.save()
                        return 'success'

                    return 'insufficient_balance'

            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda _: withdraw_amount(),
                range(2)
            ))

        wallet = Wallet.objects.get(user=user)

        self.assertEqual(results.count('success'), 1)
        self.assertEqual(
            wallet.available_balance,
            Decimal('20.00')
        )

        print('Concurrent wallet test passed!')
        print('Results:', results)
        print('Final balance:', wallet.available_balance)