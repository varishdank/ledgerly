export interface User {
  id: string;
  email: string;
  display_name: string;
  base_currency: string;
  timezone: string;
  has_financial_data: boolean;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}

export interface AccessTokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}

export interface RegisterPayload {
  display_name: string;
  email: string;
  password: string;
  base_currency: string;
  timezone: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface UpdateProfilePayload {
  display_name?: string;
  base_currency?: string;
  timezone?: string;
}

export interface FieldError {
  field: string;
  code: string;
  message: string;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: FieldError[];
    request_id: string;
  };
}
