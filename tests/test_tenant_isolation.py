import pytest

from core.context import tenant_context
from customers.models import Customer
from scheduling.models import Job

from .factories import BusinessFactory, CustomerFactory, JobFactory, UserFactory


@pytest.mark.django_db
def test_customer_queryset_is_scoped_to_current_business():
    business_a = BusinessFactory()
    business_b = BusinessFactory()
    customer_a = CustomerFactory(business=business_a)
    customer_b = CustomerFactory(business=business_b)

    with tenant_context(business_a):
        assert list(Customer.objects.all()) == [customer_a]

    with tenant_context(business_b):
        assert list(Customer.objects.all()) == [customer_b]


@pytest.mark.django_db
def test_customer_queryset_is_empty_without_tenant_context():
    BusinessFactory()
    CustomerFactory()

    assert list(Customer.objects.all()) == []


@pytest.mark.django_db
def test_job_queryset_is_scoped_to_current_business():
    business_a = BusinessFactory()
    business_b = BusinessFactory()
    job_a = JobFactory(customer__business=business_a, business=business_a)
    JobFactory(customer__business=business_b, business=business_b)

    with tenant_context(business_a):
        assert list(Job.objects.all()) == [job_a]


@pytest.mark.django_db
def test_job_api_is_scoped_to_authenticated_staff_business(client):
    business_a = BusinessFactory()
    business_b = BusinessFactory()
    job_a = JobFactory(customer__business=business_a, business=business_a)
    JobFactory(customer__business=business_b, business=business_b)

    staff = UserFactory(business=business_a)
    staff.set_password("testpass123")
    staff.save()

    client.force_login(staff)
    response = client.get("/api/jobs/")

    assert response.status_code == 200
    returned_ids = [item["id"] for item in response.json()]
    assert returned_ids == [job_a.id]


@pytest.mark.django_db
def test_job_api_returns_empty_for_unauthenticated_request(client):
    BusinessFactory()

    response = client.get("/api/jobs/")

    assert response.status_code in (401, 403)
