# from fastapi import FastAPI
# from fastapi.middleware.cors import CORSMiddleware

# from app.api.router import api_router
# from app.core.config import get_settings


# settings = get_settings()

# app = FastAPI(
#     title=settings.app_name,
#     description="Backend API for managing shared household expenses.",
#     version="1.0.0",
#     debug=settings.debug,
# )



# app.include_router(api_router)


# @app.get("/", tags=["Health"])
# def root():
#     return {
#         "message": "Welcome to the RoomSplit API",
#     }


# @app.get("/health", tags=["Health"])
# def health_check():
#     return {
#         "status": "ok",
#         "message": "RoomSplit API is running",
#     }



from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Backend API for managing shared household expenses.",
    version="1.0.0",
    debug=settings.debug,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"https?://[^/]+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/", tags=["Health"])
def root():
    return {
        "message": "Welcome to the RoomSplit API",
    }


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "message": "RoomSplit API is running",
    }