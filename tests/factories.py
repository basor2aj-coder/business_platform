from __future__ import annotations

import factory
from factory.django import DjangoModelFactory

from accounts.models import Business, User
from customers.models import Customer
from scheduling.models import Job


class BusinessFactory(DjangoModelFactory):
    class Meta:
        model = Business

    name = factory.Sequence(lambda n: f"Test Business {n}")
    slug = factory.Sequence(lambda n: f"test-business-{n}")


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User

    username = factory.Sequence(lambda n: f"user{n}")
    business = factory.SubFactory(BusinessFactory)
    role = User.Role.OWNER


class CustomerFactory(DjangoModelFactory):
    class Meta:
        model = Customer

    business = factory.SubFactory(BusinessFactory)
    first_name = factory.Sequence(lambda n: f"Customer{n}")
    phone_number = factory.Sequence(lambda n: f"+15550001{n:03d}")


class JobFactory(DjangoModelFactory):
    class Meta:
        model = Job

    business = factory.SelfAttribute("customer.business")
    customer = factory.SubFactory(CustomerFactory)
    service_type = "AC tune-up"
