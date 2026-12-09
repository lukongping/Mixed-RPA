import { describe, it, expect } from 'vitest';
import { Manager } from './manager.js';
describe('Manager', () => it('starts empty', () => expect(new Manager().info()).toEqual({ started: false, pages: 0, sessionId: 'default', sessions: [] })));
