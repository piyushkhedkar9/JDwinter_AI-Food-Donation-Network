from marshmallow import Schema, fields, validate


class RegisterSchema(Schema):
    full_name = fields.Str(required=True, validate=validate.Length(min=2, max=120))
    email = fields.Email(required=True)
    password = fields.Str(required=True, validate=validate.Length(min=10, max=128))
    role = fields.Str(load_default="donor", validate=validate.OneOf(["donor", "ngo", "volunteer"]))
    phone = fields.Str(load_default="", validate=validate.Length(max=30))
    address = fields.Str(load_default="Nagpur", validate=validate.Length(max=250))
    city = fields.Str(load_default="Nagpur", validate=validate.Length(max=100))
    latitude = fields.Float(load_default=None, allow_none=True, validate=validate.Range(min=-90, max=90))
    longitude = fields.Float(load_default=None, allow_none=True, validate=validate.Range(min=-180, max=180))
    donor_type = fields.Str(load_default="Restaurant", validate=validate.Length(max=50))
    business_name = fields.Str(load_default="", validate=validate.Length(max=160))
    license_number = fields.Str(load_default="", validate=validate.Length(max=80))
    organization_name = fields.Str(load_default="", validate=validate.Length(max=160))
    registration_no = fields.Str(load_default="", validate=validate.Length(max=80))
    food_needs = fields.Str(load_default="Cooked Meals, Bakery, Fruits", validate=validate.Length(max=250))
    capacity_servings = fields.Int(load_default=50, validate=validate.Range(min=1, max=50000))
    vehicle_type = fields.Str(load_default="Two-Wheeler", validate=validate.Length(max=60))
    service_area = fields.Str(load_default="Nagpur Central", validate=validate.Length(max=150))


class LoginSchema(Schema):
    email = fields.Email(required=True)
    password = fields.Str(required=True, validate=validate.Length(min=1, max=128))


class PasswordChangeSchema(Schema):
    current_password = fields.Str(required=True)
    new_password = fields.Str(required=True, validate=validate.Length(min=10, max=128))


class EmailResetSchema(Schema):
    token = fields.Str(required=True)
    new_password = fields.Str(required=True, validate=validate.Length(min=10, max=128))


class ChangeEmailSchema(Schema):
    new_email = fields.Email(required=True)
    password = fields.Str(required=True)
