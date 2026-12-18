from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
from tests.conftest import login


def test_multiple_contributions_permissions_balances_and_history(client):
    owner = login(client, 'deepak@example.com', 'Deepak')
    rohit = login(client, 'rohit@example.com', 'Rohit')
    outsider = login(client, 'outsider@example.com', 'Outsider')
    today = datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()
    group = client.post('/api/v1/groups', headers=owner, json={'name': 'Flat'}).json()['id']
    base = f'/api/v1/groups/{group}'
    deepak = client.get(base + '/members', headers=owner).json()[0]['id']
    response = client.post(base + '/members', headers=owner, json={'email': 'rohit@example.com', 'joined_date': today})
    assert response.status_code == 201, response.text
    rohit_id = response.json()['id']
    payload = {'title': 'Groceries', 'expense_date': today, 'period_start': today, 'period_end': today, 'member_ids': [deepak, rohit_id],
               'contributions': [{'member_id': deepak, 'amount': '230.00'}]}
    response = client.post(base + '/simple-expenses', headers=owner, json=payload)
    assert response.status_code == 201, response.text
    expense = response.json()
    url = base + '/expenses/' + expense['id'] + '/contributions'
    response = client.put(url, headers=rohit, json={'contributions': [{'member_id': rohit_id, 'amount': '70.00'}]})
    assert response.status_code == 200, response.text
    assert Decimal(response.json()['total_amount']) == Decimal('300')
    balances = {b['name']: Decimal(b['net_balance']) for b in client.get(base + '/balances', headers=owner).json()}
    assert balances == {'Deepak': Decimal('80'), 'Rohit': Decimal('-80')}
    assert client.put(url, headers=rohit, json={'contributions': [{'member_id': deepak, 'amount': '1.00'}]}).status_code == 403
    assert client.put(url, headers=outsider, json={'contributions': [{'member_id': deepak, 'amount': '1.00'}]}).status_code == 404
    assert client.put(base + '/expenses/' + expense['id'], headers=owner, json={
        'title':'Bad', 'expense_date':today, 'paid_by_member_id':deepak,
        'items':[{'name':'bad','quantity':1,'unit_price':'1','member_ids':[deepak]}]}).status_code == 409
    result = client.post(base + '/settlements/complete', headers=owner)
    assert result.status_code == 201, result.text
    assert len(result.json()['snapshot']['expenses'][0]['contributions']) == 2
    assert client.put(url, headers=rohit, json={'contributions': [{'member_id': rohit_id, 'amount': '71'}]}).status_code == 409
    assert all(Decimal(b['net_balance']) == 0 for b in client.get(base + '/balances', headers=owner).json())


def test_admin_can_add_others_and_zero_total_rejected_atomically(client):
    owner = login(client)
    today = datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()
    group = client.post('/api/v1/groups', headers=owner, json={'name': 'Flat'}).json()['id']
    base = f'/api/v1/groups/{group}'
    payer = client.get(base + '/members', headers=owner).json()[0]['id']
    guest = client.post(base + '/guests', headers=owner, json={'name':'Guest','joined_date':today}).json()['id']
    payload = {'title':'Food', 'expense_date':today, 'period_start':today, 'period_end':today, 'member_ids':[payer,guest],
               'contributions':[{'member_id':payer,'amount':'230'}, {'member_id':guest,'amount':'70'}]}
    response = client.post(base + '/simple-expenses', headers=owner, json=payload)
    assert response.status_code == 201, response.text
    expense_id = response.json()['id']
    url = base + '/expenses/' + expense_id + '/contributions'
    response = client.put(url, headers=owner, json={'contributions':[{'member_id':payer,'amount':'0'}, {'member_id':guest,'amount':'0'}]})
    assert response.status_code == 400
    saved = client.get(base + '/expenses/' + expense_id, headers=owner).json()
    assert Decimal(saved['total_amount']) == Decimal('300')
    assert len(saved['contributions']) == 2


def test_three_ten_day_people_and_one_five_day_person(client):
    from datetime import timedelta
    owner = login(client)
    today = datetime.now(ZoneInfo('Asia/Kolkata')).date()
    start = today - timedelta(days=9)
    group = client.post('/api/v1/groups', headers=owner, json={'name': 'Flat'}).json()['id']
    base = f'/api/v1/groups/{group}'
    first = client.get(base + '/members', headers=owner).json()[0]['id']
    response = client.put(base + '/members/' + first + '/dates', headers=owner, json={'joined_date': start.isoformat()})
    assert response.status_code == 200, response.text
    others = []
    for name, joined in [('Second', start), ('Third', start), ('Fourth', today - timedelta(days=4))]:
        response = client.post(base + '/guests', headers=owner, json={'name': name, 'joined_date': joined.isoformat()})
        assert response.status_code == 201, response.text
        others.append(response.json()['id'])
    payload = {'title': 'Food for ten days', 'expense_date': today.isoformat(),
               'period_start': start.isoformat(), 'period_end': today.isoformat(),
               'member_ids': [first, *others], 'contributions': [
                   {'member_id': mid, 'amount': '40.00'} for mid in [first, *others[:2]]]}
    created = client.post(base + '/simple-expenses', headers=owner, json=payload)
    assert created.status_code == 201, created.text
    expense = created.json()
    shares = {s['member_id']: Decimal(s['amount']) for s in expense['items'][0]['splits']}
    assert Decimal(expense['total_amount']) == Decimal('120')
    assert shares[others[2]] == Decimal('17.14')
    assert sum(shares.values()) == Decimal('120')
    assert sorted(shares[mid] for mid in [first, *others[:2]]) == [Decimal('34.28'), Decimal('34.29'), Decimal('34.29')]
    balances = {b['member_id']: Decimal(b['net_balance']) for b in client.get(base + '/balances', headers=owner).json()}
    assert balances[others[2]] == Decimal('-17.14')
    assert sum(balances.values()) == 0
    preview = client.get(base + '/settlement-preview', headers=owner)
    assert preview.status_code == 200, preview.text
    assert sum(Decimal(t['amount']) for t in preview.json()['transfers']) == Decimal('17.14')


def test_three_paid_40_20_60_and_add_five_day_guest_later(client):
    from datetime import timedelta
    owner = login(client)
    today = datetime.now(ZoneInfo('Asia/Kolkata')).date()
    start = today - timedelta(days=9)
    gid = client.post('/api/v1/groups', headers=owner, json={'name':'Home'}).json()['id']
    base = f'/api/v1/groups/{gid}'
    one = client.get(base + '/members', headers=owner).json()[0]['id']
    assert client.put(base + '/members/' + one + '/dates', headers=owner, json={'joined_date':start.isoformat()}).status_code == 200
    two = client.post(base + '/guests', headers=owner, json={'name':'Two', 'joined_date':start.isoformat()}).json()['id']
    three = client.post(base + '/guests', headers=owner, json={'name':'Three', 'joined_date':start.isoformat()}).json()['id']
    contributions = [{'member_id':one, 'amount':'40'}, {'member_id':two, 'amount':'20'}, {'member_id':three, 'amount':'60'}]
    payload = {'title':'Food', 'expense_date':today.isoformat(), 'period_start':start.isoformat(), 'period_end':today.isoformat(), 'member_ids':[one,two,three], 'contributions':contributions}
    response = client.post(base + '/simple-expenses', headers=owner, json=payload)
    assert response.status_code == 201, response.text
    expense = response.json()
    balances = {b['member_id']: Decimal(b['net_balance']) for b in client.get(base + '/balances', headers=owner).json()}
    assert balances == {one:Decimal('0'), two:Decimal('-20'), three:Decimal('20')}
    fourth = client.post(base + '/guests', headers=owner, json={'name':'Fourth', 'joined_date':(today-timedelta(days=4)).isoformat()}).json()['id']
    update = {'title':'Food', 'period_start':start.isoformat(), 'period_end':today.isoformat(), 'member_ids':[one,two,three,fourth], 'contributions':contributions}
    response = client.put(base + '/expenses/' + expense['id'] + '/contributions', headers=owner, json=update)
    assert response.status_code == 200, response.text
    shares = {s['member_id']:Decimal(s['amount']) for s in response.json()['items'][0]['splits']}
    assert shares[fourth] == Decimal('17.14')
    assert sum(shares.values()) == Decimal('120')
