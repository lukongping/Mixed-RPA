import{describe,it,expect}from'vitest';import{useStore}from'./store';describe('store',()=>it('serializes',()=>expect(useStore.getState().serialize().nodes[0].type).toBe('start')));
