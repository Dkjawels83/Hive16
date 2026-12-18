RoomSplit
RoomSplit is a roommate expense-management application designed to
make shared household spending transparent and easy to settle.

Roommates can record grocery purchases item by item, choose who
participated in each item, calculate equal or custom shares, track who
paid, and generate a simplified list of payments needed to settle
outstanding balances.
Project status: Planning / backend foundation. The repository
structure is being prepared. Features described below are the intended
design and are not necessarily implemented yet.

Table of contents
- Project goals
- Planned features
- How expense splitting works
- Roommate joining and leaving
- Settlement and history
- Technology stack
- Backend architecture
- Repository structure
- Database design
- Getting started
- Environment variables
- Development conventions
- API design (planned)
- Testing strategy
- Security considerations
- Deployment direction
- Roadmap
- Contributing
- License
Project goals
In a shared household, people regularly buy groceries and other common
items. One roommate may pay for milk, another may buy vegetables, and
someone else may pay for breakfast. Calculating each person's share
manually in a diary becomes difficult, especially when roommates join or
leave during a billing period.

RoomSplit aims to provide one shared record of:
1. What was purchased.
2. Who paid for each purchase.
3. Which roommates participated in each item.
4. How much each roommate owes or should receive.
5. Which payments have actually been made.
6. Which settlement periods are completed and archived.
The system is intended for small household groups, initially around 5--6
roommates, while keeping the design suitable for larger groups.
Planned features
1. Household groups and members
- Create a household group.
- Register and authenticate users.
- Add or invite roommates.
- Assign group roles such as owner/admin and member.
- Record each member's joining date and leaving date.
- Preserve historical membership and expense records when someone
  leaves.
- Allow a former roommate to join again as a new membership period.
2. Item-wise expense entry
An expense can contain multiple purchased items.

Example:

  Item          Quantity   Unit price      Total
  Milk          2 litres          ₹60       ₹120
Haldi         1 packet          ₹30        ₹30
Mirch         1 packet          ₹40        ₹40
Breakfast            1         ₹250       ₹250
Total                             ₹440

For each item, the person recording the expense can select the
participating roommates. This allows different items in the same
shopping trip to have different participants.

Planned item-level options:
- Equal split between selected participants.
- Custom amount split.
- Percentage split.
- Quantity/weighted split if required by the household rules.
- Personal item assigned to one member only.
The expense payer and the people sharing an item are separate concepts.
For example, one roommate may pay the full shop bill while five
roommates share the cost.
3. Expense categories
Planned categories include:
- Groceries
- Milk and dairy
- Vegetables and fruits
- Breakfast
- Household supplies
- Rent
- Electricity
- Internet
- Other
Categories will support summaries and reports.
4. Roommate joining and leaving
RoomSplit will support two allocation approaches:

Expense-wise participation

Each item has an explicit participant list. A person who joins later is
not charged for items purchased before they joined.

Person-day allocation

For agreed period-based expenses, such as rent or another shared monthly
cost, the group may allocate costs using the number of days each member
stayed during the period.

Example:
- Five roommates stay for 30 days.
- A sixth roommate stays for 5 days.
- Total person-days = (5 × 30) + (1 × 5) = 155.
For a ₹6,000 expense allocated by person-days:
- Cost per person-day = ₹6,000 / 155.
- The additional roommate's share for 5 days is approximately
  ₹193.55.
The household must choose and agree on the allocation policy for each
type of expense. Joining and leaving dates alone should not silently
change the participants of already-recorded item expenses.
5. Automatic balances
The application will calculate each member's net position:

Net balance = Amount paid for shared expenses - Allocated expense share
- Positive balance: the member should receive money.
- Negative balance: the member needs to pay money.
- Zero balance: the member is settled.
Balances must be calculated from recorded contributions, allocations,
adjustments, and confirmed transfers. A generated settlement is a
proposal until payments are confirmed.
6. Debt simplification
RoomSplit will use a settlement algorithm to reduce the number of
transfers required.

Example:

  Member     Net balance
  A                +₹500
B                +₹300
C                -₹400
D                -₹250
E                -₹150

One valid simplified settlement is:

  Payer   Receiver     Amount
  C       A              ₹400
D       A              ₹100
D       B              ₹150
E       B              ₹150

The algorithm must verify that total amounts owed equal total amounts
receivable and that the resulting transfers settle all balances. The
exact transfer arrangement may vary when multiple valid arrangements
exist.
7. Payments
- Record roommate-to-roommate payments.
- Support cash, UPI, and other manually recorded methods.
- Support partial payments.
- Track pending, partially paid, and completed transfers.
- Record payment references and timestamps where available.
- Keep payment confirmation separate from settlement generation.
RoomSplit will initially record payments; it will not directly move
money or claim that a UPI transfer succeeded without confirmation.
8. Settlement periods and history
- Generate a settlement for a selected date range.
- Review included expenses, shares, balances, and proposed transfers.
- Confirm transfers as payments are made.
- Close a settlement only when its required transfers are completed or
  an authorized user explicitly resolves outstanding amounts.
- Preserve a snapshot of the closed settlement.
- Keep previous periods available for history and reports.
- Correct historical mistakes through auditable adjustments rather
  than silently changing closed records.
9. Dashboard and reports
Planned dashboard information:
- Total household expenses.
- Current amount owed and receivable by each member.
- Recent purchases.
- Pending transfers.
- Monthly and category-wise spending.
- Individual contribution and allocated share.
- Settlement history.
Planned exports include PDF and spreadsheet reports.
How expense splitting works
For each expense item:
1. Record the item, quantity, unit price, and total.
2. Record the member who paid for the purchase.
3. Select the participating members.
4. Select the split method.
5. Calculate and validate each member's share.
6. Save the item and its allocations together in a database
   transaction.
For an equal split:

Share per member = Item total / Number of participants

For a custom split, the user supplies the intended amounts or weights.
The backend validates that the allocations add up to the item total,
applying the project's defined rounding policy.

Money precision: Use Python Decimal and PostgreSQL NUMERIC, not
binary floating-point values, for currency calculations. Any remainder
caused by rounding must be allocated deterministically so that the sum
of shares always equals the item total.
Technology stack
Backend
  Technology       Purpose
  Python           Main programming language
FastAPI          REST API framework
Pydantic         Request and response validation
SQLAlchemy 2.x   ORM and database access
PostgreSQL       Relational database
Psycopg 3        PostgreSQL driver
Alembic          Database schema migrations
JWT              Token-based authentication
Argon2           Password hashing
Pytest           Automated tests
HTTPX            API testing

The initial backend will use synchronous SQLAlchemy sessions to keep the
first implementation straightforward. Async database access can be
considered later if measurements show it is necessary.
Frontend (planned)
- React
- TypeScript
- Tailwind CSS
- React Query
- Recharts
Infrastructure and deployment (planned)
- GitHub for source control.
- Docker for containerization.
- Vercel for the frontend.
- AWS App Runner for the FastAPI backend.
- Amazon ECR for backend container images.
- Amazon RDS for PostgreSQL.
- AWS Secrets Manager for production secrets.
- Amazon CloudWatch for logs and monitoring.
Backend architecture
RoomSplit will use a modular monolith. The backend will be one
deployable FastAPI application with clearly separated modules.

Typical request flow:

API router → service → calculator/repository → database

Responsibilities:
- API routers: Handle HTTP requests, dependencies, status codes,
  and response schemas.
- Schemas: Validate incoming data and define response structures.
- Services: Enforce business rules and coordinate transactions.
- Calculators: Implement equal/custom splits, person-day
  allocation, and debt simplification.
- Repositories: Encapsulate database queries.
- Models: Define SQLAlchemy database mappings.
- Core: Hold configuration, security, logging, and shared
  exceptions.
Complex financial calculations should not be placed directly in API
route functions.
Repository structure
roomsplit-backend/
│
├── app/
│   ├── __init__.py
│   ├── main.py
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── router.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── auth.py
│   │       ├── users.py
│   │       ├── groups.py
│   │       ├── members.py
│   │       ├── expenses.py
│   │       ├── payments.py
│   │       ├── settlements.py
│   │       ├── dashboard.py
│   │       └── analytics.py
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── exceptions.py
│   │   └── logging.py
│   │
│   ├── db/
│   │   ├── __init__.py
│   │   ├── session.py
│   │   ├── base.py
│   │   └── init_db.py
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── group.py
│   │   ├── group_member.py
│   │   ├── expense.py
│   │   ├── expense_item.py
│   │   ├── expense_split.py
│   │   ├── payment.py
│   │   ├── settlement.py
│   │   ├── settlement_balance.py
│   │   ├── settlement_transfer.py
│   │   └── activity_log.py
│   │
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── user.py
│   │   ├── group.py
│   │   ├── member.py
│   │   ├── expense.py
│   │   ├── payment.py
│   │   ├── settlement.py
│   │   └── common.py
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth_service.py
│   │   ├── user_service.py
│   │   ├── group_service.py
│   │   ├── member_service.py
│   │   ├── expense_service.py
│   │   ├── payment_service.py
│   │   ├── settlement_service.py
│   │   └── analytics_service.py
│   │
│   ├── calculators/
│   │   ├── __init__.py
│   │   ├── equal_split.py
│   │   ├── custom_split.py
│   │   ├── person_day.py
│   │   └── debt_simplifier.py
│   │
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── user_repository.py
│   │   ├── group_repository.py
│   │   ├── expense_repository.py
│   │   └── settlement_repository.py
│   │
│   └── utils/
│       ├── __init__.py
│       ├── pagination.py
│       ├── money.py
│       └── datetime.py
│
├── migrations/
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_groups.py
│   ├── test_expenses.py
│   ├── test_splits.py
│   ├── test_settlements.py
│   └── test_payments.py
│
├── .env.example
├── .gitignore
├── alembic.ini
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── README.md
└── run.py
This is the planned structure. Files will be implemented incrementally;
an existing empty file does not mean its feature is complete.
Database design
The initial relational model is expected to include these entities:

  Table                    Purpose
  users                  User accounts and authentication identity
groups                 Household groups
group_members          Membership periods and group roles
expenses               Expense header, payer, date, and group
expense_items          Individual purchased items
expense_splits         Per-member allocation for each item
payments               Actual transfers between members
settlements            Settlement period and status
settlement_expenses    Expenses included in a settlement snapshot
settlement_balances    Member balances at settlement generation
settlement_transfers   Proposed and confirmed transfers
expense_adjustments    Auditable corrections
activity_logs          Important changes and actions
group_invitations      Invitations to join a household

Database design principles:
- Use UUID primary keys.
- Use NUMERIC for monetary amounts.
- Use timezone-aware timestamps for events.
- Keep historical membership records.
- Use foreign keys and appropriate unique/check constraints.
- Use database transactions for multi-record operations.
- Avoid deleting financial history.
- Preserve settlement snapshots after closure.
The final schema and constraints will be refined before the first
production migration.
Getting started
Prerequisites
Install the following tools:
- Python 3.11 or newer.
- PostgreSQL 15 or newer.
- Git.
- Visual Studio Code or another editor.
1. Clone the repository
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd roomsplit-backend
2. Create a virtual environment
Windows PowerShell:
python -m venv venv
venv\Scripts\Activate.ps1
Ubuntu/Linux/macOS:
python3 -m venv venv
source venv/bin/activate
3. Install dependencies
Once requirements.txt has been populated:
pip install -r requirements.txt
4. Configure environment variables
Copy .env.example to .env and set the local PostgreSQL connection
details and application secrets.

Windows PowerShell:
Copy-Item .env.example .env
Linux/macOS:
cp .env.example .env
Do not commit .env or real credentials.
5. Run the application
Once the FastAPI application and its entry point have been implemented:
uvicorn app.main:app --reload
The planned local endpoints are:
- API base: http://127.0.0.1:8000
- Interactive Swagger documentation: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
These URLs become available after the application foundation is
implemented.
Environment variables
The .env.example file will document the following configuration:

  Variable                        Description
  APP_NAME                      Application name
APP_ENV                       development, test, or production
DEBUG                         Debug mode
DATABASE_URL                  PostgreSQL connection string
SECRET_KEY                    Application signing secret
ACCESS_TOKEN_EXPIRE_MINUTES   Access token lifetime
REFRESH_TOKEN_EXPIRE_DAYS     Refresh token lifetime
CORS_ORIGINS                  Allowed frontend origins

Production secrets should be injected through a managed secrets service
rather than committed to source control.
Development conventions
Code quality
- Follow PEP 8.
- Use type hints.
- Prefer small, focused functions.
- Keep API, service, repository, and calculation responsibilities
  separate.
- Use Pydantic schemas for request/response validation.
- Use SQLAlchemy 2.x style mappings and queries.
- Keep configuration outside business logic.
Financial correctness
- Never use float for currency calculations.
- Use Decimal in Python and NUMERIC in PostgreSQL.
- Define a consistent currency precision and rounding policy.
- Ensure allocated shares equal each item's total.
- Ensure total creditor balances equal total debtor balances.
- Use transactions for expense creation and settlement operations.
- Test partial payments and rounding edge cases.
Git workflow
Use meaningful commit messages, for example:
chore: initialize backend project structure
feat: add user authentication
feat: add household group management
feat: implement item-wise expense creation
feat: add equal expense splitting
test: add settlement calculation tests
fix: handle expense rounding remainder
API design (planned)
The initial API will use versioned routes under /api/v1.

  Method   Endpoint                                   Purpose
  POST     /auth/register                           Register an account
POST     /auth/login                              Authenticate a user
POST     /auth/refresh                            Refresh authentication
GET      /users/me                                Get current user
POST     /groups                                  Create a household
GET      /groups                                  List user's groups
POST     /groups/{group_id}/members               Add/invite a member
PATCH    /members/{member_id}                     Update membership
POST     /groups/{group_id}/expenses              Create an expense
GET      /groups/{group_id}/expenses              List expenses
GET      /groups/{group_id}/balances              Get current balances
POST     /groups/{group_id}/settlements           Generate settlement
GET      /settlements/{settlement_id}             Get settlement details
POST     /settlements/{settlement_id}/transfers   Record a transfer
GET      /groups/{group_id}/history               View settlement history
GET      /groups/{group_id}/analytics             View expense analytics

The API contract may change as business rules are finalized.
Testing strategy
Testing is particularly important because incorrect financial
calculations can cause disputes between roommates.

Planned test coverage:
Unit tests
- Equal split across different participant counts.
- Custom amount and percentage splits.
- Rounding remainder allocation.
- Person-day allocation.
- Debt simplification.
- Zero and negative amount validation.
- Unbalanced settlement detection.
Integration tests
- User registration and login.
- Group creation and membership.
- Adding an expense with multiple items.
- Saving participant allocations.
- Recording a partial payment.
- Generating and closing a settlement.
- Enforcing group-level authorization.
Important invariants
1. The sum of item allocations must equal the item total.
2. The sum of expense item totals must equal the expense total.
3. The sum of all net balances must equal zero for a fully accounted
   period.
4. A member must not be charged for an item they did not participate
   in.
5. A closed settlement must remain historically reproducible.
6. A partial transfer must not be treated as fully paid.
7. A user must not access another group's records without membership
   and permission.
Security considerations
- Hash passwords with Argon2.
- Protect authenticated routes.
- Verify group membership and roles for every group-level operation.
- Never expose database credentials to the frontend.
- Use HTTPS in deployed environments.
- Restrict database network access to the backend.
- Validate and sanitize user-controlled input.
- Apply sensible API rate limits.
- Store secrets outside Git.
- Keep audit records for important financial changes.
- Use secure token storage and appropriate expiration/refresh
  policies.
Deployment direction
The planned deployment architecture is:
Users
  |
  v
Vercel (React frontend)
  |
  | HTTPS API requests
  v
AWS App Runner (FastAPI backend)
  |
  | Private VPC connection
  v
AWS RDS PostgreSQL
Additional planned services:
- Amazon ECR for container images.
- AWS Secrets Manager for production secrets.
- CloudWatch for application logs and monitoring.
- GitHub Actions for backend testing and deployment.
The initial application will use the default Vercel and App Runner HTTPS
hostnames. A custom domain is not required for the first deployment.

Deployment configuration will be added after the backend is functional
and tested locally.
Roadmap
Phase 1 --- Backend foundation
- [ ] Initialize FastAPI application.
- [ ] Configure environment settings.
- [ ] Configure PostgreSQL connection.
- [ ] Configure SQLAlchemy models base.
- [ ] Initialize Alembic.
- [ ] Add health-check endpoint.
- [ ] Add initial automated tests.
Phase 2 --- Authentication and groups
- [ ] User registration.
- [ ] Login and token handling.
- [ ] Current-user endpoint.
- [ ] Create household group.
- [ ] Invite and manage roommates.
- [ ] Joining and leaving membership periods.
Phase 3 --- Expense management
- [ ] Create item-wise expenses.
- [ ] Add multiple items to an expense.
- [ ] Record who paid.
- [ ] Select item participants.
- [ ] Implement equal splitting.
- [ ] Implement custom splitting.
- [ ] Implement person-day allocation.
- [ ] Validate totals and rounding.
Phase 4 --- Balances and settlements
- [ ] Calculate member balances.
- [ ] Implement debt simplification.
- [ ] Generate settlement snapshots.
- [ ] Record payments.
- [ ] Support partial payments.
- [ ] Close completed settlements.
- [ ] Preserve settlement history.
- [ ] Add auditable corrections.
Phase 5 --- Dashboard and reporting
- [ ] Expense summaries.
- [ ] Member-wise balances.
- [ ] Monthly analytics.
- [ ] Category reports.
- [ ] PDF and spreadsheet exports.
Phase 6 --- Production readiness
- [ ] Complete automated test coverage.
- [ ] Add Docker configuration.
- [ ] Add GitHub Actions CI/CD.
- [ ] Deploy backend to AWS App Runner.
- [ ] Configure private RDS networking.
- [ ] Configure production secrets.
- [ ] Configure monitoring and backups.
Contributing
RoomSplit is being developed incrementally.

Before contributing:
1. Discuss significant changes to financial business rules.
2. Keep database migrations consistent with model changes.
3. Add tests for calculation and settlement changes.
4. Avoid modifying historical settlement records without an auditable
   correction.
5. Use clear commit messages.
License
A license has not yet been selected. Until one is added to the
repository, all rights are reserved